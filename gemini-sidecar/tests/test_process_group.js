// gemini-sidecar/tests/test_process_group.js
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const cp = require('node:child_process');
const fs = require('node:fs');

function trackTimers(t) {
    const orig = globalThis.setTimeout;
    const created = [];
    t.mock.method(globalThis, 'setTimeout', (...args) => {
        const h = orig(...args);
        created.push(h);
        return h;
    });
    return created;
}

describe('Process Group Reaper (T-04)', () => {
    it('T-04a: trackedSpawn running setsid DARWIN_RUN_TOKEN grandchild pipe-holder', { skip: process.platform !== 'linux' }, async (t) => {
        const pg = require('../process-group.js');
        const token = 'test-token-a';
        const script = `
            const cp = require('child_process');
            cp.spawn('node', ['-e', 'setInterval(() => {}, 1000)'], { detached: true, stdio: ['ignore', 1, 2] });
            console.log('stdout tail');
            process.exit(0);
        `;
        const child = pg.trackedSpawn(cp.spawn, 'node', ['-e', script], { env: { ...process.env, DARWIN_RUN_TOKEN: token }, stdio: ['ignore', 'pipe', 'pipe'] });
        
        let out = '';
        child.stdout.on('data', d => out += d.toString());
        
        const closePromise = new Promise((resolve) => child.on('close', resolve));
        
        const closeResult = await Promise.race([
            closePromise.then(() => 'closed'),
            new Promise(r => setTimeout(() => r('timeout'), 3500))
        ]);
        
        try {
            assert.equal(closeResult, 'closed', 'Child did not close within 3.5s');
            assert.match(out, /stdout tail/);
        } finally {
            try { process.kill(-child.pid, 'SIGKILL'); } catch(e) {}
            try { 
                const pids = pg.findPidsByRunToken(token);
                pids.forEach(p => { try { process.kill(p.pid, 'SIGKILL') } catch(e) {} });
            } catch(e) {}
        }
    });

    it('T-04b: SIGTERM-trapping delayed-chunk pipe-holder', { skip: process.platform !== 'linux' }, async (t) => {
        const pg = require('../process-group.js');
        const script = `
            const cp = require('child_process');
            const g = cp.spawn('node', ['-e', "process.on('SIGTERM', () => { setTimeout(() => console.log('delayed chunk'), 150); }); process.send('ready'); setInterval(() => {}, 1000);"], { detached: true, stdio: ['ignore', 1, 2, 'ipc'] });
            g.once('message', () => { console.log('leader'); g.disconnect(); process.exit(0); });
        `;
        const child = pg.trackedSpawn(cp.spawn, 'node', ['-e', script], { env: { ...process.env, DARWIN_RUN_TOKEN: 'token-b' }, stdio: ['ignore', 'pipe', 'pipe'] });
        
        let out = '';
        child.stdout.on('data', d => out += d.toString());
        
        const closePromise = new Promise((resolve) => child.on('close', resolve));
        
        const closeResult = await Promise.race([
            closePromise.then(() => 'closed'),
            new Promise(r => setTimeout(() => r('timeout'), 3500))
        ]);
        
        try {
            assert.equal(closeResult, 'closed', 'Child did not close within 3.5s');
            assert.match(out, /delayed chunk/);
        } finally {
            try { process.kill(-child.pid, 'SIGKILL'); } catch(e) {}
            try { 
                const pids = pg.findPidsByRunToken('token-b');
                pids.forEach(p => { try { process.kill(p.pid, 'SIGKILL') } catch(e) {} });
            } catch(e) {}
        }
    });

    it('T-04c: EventEmitter mock (child.pid === undefined)', (t) => {
        const pg = require('../process-group.js');
        const child = new EventEmitter();
        assert.equal(pg.hasValidPgid(child), false);
        const timers = trackTimers(t);
        pg.attachExitPipeDrain(child);
        assert.equal(timers.length, 0);
        
        // Zero process.kill(-1, ...) errors
        pg.signalChildTree(child);
        pg.sweepOrphanProcessGroup(child);
    });

    it('T-04d: Tokenless setsid pipe-holder', { skip: process.platform !== 'linux' }, async (t) => {
        const pg = require('../process-group.js');
        const script = `
            const cp = require('child_process');
            cp.spawn('node', ['-e', 'setInterval(() => {}, 1000)'], { detached: true, stdio: ['ignore', 1, 2] });
            process.exit(0);
        `;
        const env = { ...process.env };
        delete env.DARWIN_RUN_TOKEN;
        const child = pg.trackedSpawn(cp.spawn, 'node', ['-e', script], { env, stdio: ['ignore', 'pipe', 'pipe'] });
        
        const closePromise = new Promise((resolve) => child.on('close', resolve));
        const closeResult = await Promise.race([
            closePromise.then(() => 'closed'),
            new Promise(r => setTimeout(() => r('timeout'), 3500))
        ]);
        
        try {
            assert.equal(closeResult, 'closed', 'Child did not close within 3.5s');
        } finally {
            try { process.kill(-child.pid, 'SIGKILL'); } catch(e) {}
        }
    });

    it('findPidsByRunToken parses comm with spaces and parentheses', (t) => {
        const pg = require('../process-group.js');
        
        t.mock.method(fs, 'readdirSync', () => ['101', '102', '103']);
        
        t.mock.method(fs, 'readFileSync', (p) => {
            if (p === '/proc/101/environ') return Buffer.from('DARWIN_RUN_TOKEN=my-token\0OTHER=1');
            if (p === '/proc/101/stat') return Buffer.from('101 (my (proc) name) S 1 101 101 0 -1 4194560');
            
            if (p === '/proc/102/environ') return Buffer.from('DARWIN_RUN_TOKEN=my-token\0');
            if (p === '/proc/102/stat') return Buffer.from('102 (zombie proc) Z 1 101 101 0 -1 4194560'); // Zombie
            
            if (p === '/proc/103/environ') return Buffer.from('OTHER=1\0');
            if (p === '/proc/103/stat') return Buffer.from('103 (other) S 1 101 101 0 -1 4194560');
            
            throw new Error('ENOENT');
        });
        
        const pids = pg.findPidsByRunToken('my-token');
        assert.deepEqual(pids, [{ pid: 101, pgid: 101 }]); // Excludes 102 (zombie), 103 (no token)
    });
});

describe('Crash Diagnostics (T-05)', () => {
    it('Exited leader with live token-verified PGID', async (t) => {
        const pg = require('../process-group.js');
        
        let killed = [];
        t.mock.method(process, 'kill', (pid, sig) => {
            killed.push({pid, sig});
        });
        
        t.mock.method(fs, 'readdirSync', () => ['1001', '1002', '1003', '1004']);
        t.mock.method(fs, 'readFileSync', (p) => {
            if (p === '/proc/1001/environ') return Buffer.from('DARWIN_RUN_TOKEN=foo\0OTHER=1');
            if (p === '/proc/1001/stat') return Buffer.from('1001 (proc1) S 1 999 999 0 -1 4194560');
            
            if (p === '/proc/1002/environ') return Buffer.from('DARWIN_RUN_TOKEN=foo\0');
            if (p === '/proc/1002/stat') return Buffer.from('1002 (proc2) S 1 999 999 0 -1 4194560');
            
            if (p === '/proc/1003/environ') return Buffer.from('DARWIN_RUN_TOKEN=foo\0');
            if (p === '/proc/1003/stat') return Buffer.from('1003 (proc3) S 1 888 888 0 -1 4194560');

            if (p === '/proc/1004/environ') return Buffer.from('DARWIN_RUN_TOKEN=foo\0');
            if (p === '/proc/1004/stat') return Buffer.from('1004 (proc4) S 1 888 888 0 -1 4194560');
            
            throw new Error('ENOENT');
        });
        
        const child = new EventEmitter();
        child.pid = 999;
        child.pgid = 999;
        child.exitCode = 0;
        child._darwinRunToken = 'foo';
        
        pg.signalChildTree(child, 'SIGTERM');
        
        // Assert individual signaling
        assert.ok(killed.some(k => k.pid === 1001 && k.sig === 'SIGTERM'));
        assert.ok(killed.some(k => k.pid === 1002 && k.sig === 'SIGTERM'));
        assert.ok(killed.some(k => k.pid === 1003 && k.sig === 'SIGTERM'));
        assert.ok(killed.some(k => k.pid === 1004 && k.sig === 'SIGTERM'));
        
        // Sweep
        pg.sweepOrphanProcessGroup(child, 10);
        await new Promise(r => setTimeout(r, 50));
        assert.ok(killed.some(k => k.pid === -999 && k.sig === 'SIGKILL'));
        assert.ok(!killed.some(k => k.pid === 0 || k.pid === -1));
    });

    it('formatCrashDiagnostic formats correctly', () => {
        const cd = require('../crash-diagnostics.js');
        const result = cd.formatCrashDiagnostic({ code: 1, signal: 'SIGTERM', stderr: 'fatal error', stdout: 'tail' });
        assert.match(result, /\[CRASH\] exit=1 signal=SIGTERM stderr=fatal error/);
    });

    it('buildFailedResult handles non-zero code', () => {
        const cd = require('../crash-diagnostics.js');
        const res = cd.buildFailedResult({ code: 1, signal: null, stderr: 'error', stdout: 'tail', usedModel: 'm' });
        assert.equal(res.status, 'failed');
        assert.match(res.output, /\[CRASH\] exit=1.*stderr=error/);
    });

    it('isPoisonedProcessFailure detects code', () => {
        const cd = require('../crash-diagnostics.js');
        assert.equal(cd.isPoisonedProcessFailure({ errorCode: 'EAGAIN' }), true);
        assert.equal(cd.isPoisonedProcessFailure({ timedOut: true, errorCode: 'EAGAIN' }), false);
        assert.equal(cd.isPoisonedProcessFailure({ code: 1, stderr: 'plain error', cgroupDir: '/nonexistent' }), false);
        assert.equal(cd.isPoisonedProcessFailure({ code: undefined, signal: null, stderr: '' }), false);
    });
});

