// BlackBoard/ui/src/components/cortex/BrainCore.test.tsx
// @ai-rules:
// 1. [Pattern]: Red-First 4-layer ATDD suite for BrainCore Three.js lifecycle, GPU disposal,
//    StrictMode async unmount safety, WebGL error/0x0 guards, 30fps throttle, and hidden/blur/context-lost RAF pause.
// 2. [Constraint]: vi.mock('three') and vi.mock('three/addons/...') MUST stay hoisted at top-level with vi.hoisted()
//    so dynamic await import(...) inside BrainCore.tsx is intercepted cleanly.
// 3. [Constraint]: Uses only standard Vitest matchers (testSetup.ts does not load jest-dom).
import { StrictMode } from 'react';
import { render, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

interface DisposableMock {
  dispose: ReturnType<typeof vi.fn>;
}

interface MockVector2 {
  x: number;
  y: number;
}

interface MockRendererInstance {
  domElement: HTMLCanvasElement;
  setSize: ReturnType<typeof vi.fn>;
  setPixelRatio: ReturnType<typeof vi.fn>;
  setClearColor: ReturnType<typeof vi.fn>;
  dispose: ReturnType<typeof vi.fn>;
  forceContextLoss: ReturnType<typeof vi.fn>;
  getContext: ReturnType<typeof vi.fn>;
}

interface MockComposerInstance {
  addPass: ReturnType<typeof vi.fn>;
  render: ReturnType<typeof vi.fn>;
  setSize: ReturnType<typeof vi.fn>;
  dispose: ReturnType<typeof vi.fn>;
}

interface MockBloomPassInstance extends DisposableMock {
  resolution: MockVector2;
  strength: number;
  radius: number;
  threshold: number;
}

interface MockCameraInstance {
  fov: number;
  aspect: number;
  near: number;
  far: number;
  position: { set: ReturnType<typeof vi.fn> };
  updateProjectionMatrix: ReturnType<typeof vi.fn>;
}

interface MockMeshNode {
  geometry: DisposableMock;
  material: DisposableMock | DisposableMock[];
}

interface DeferredGltf {
  promise: Promise<{ scene: { scale: { setScalar: ReturnType<typeof vi.fn> }; rotation: { y: number }; position: { y: number }; traverse: (cb: (child: unknown) => void) => void } }>;
  resolve: () => void;
  reject: (err: unknown) => void;
}

const threeState = vi.hoisted(() => ({
  rendererCtorThrows: false,
  contextLost: false,
  elapsedSec: 0,
  renderers: [] as MockRendererInstance[],
  composers: [] as MockComposerInstance[],
  renderPasses: [] as DisposableMock[],
  bloomPasses: [] as MockBloomPassInstance[],
  cameras: [] as MockCameraInstance[],
  orbGeometries: [] as DisposableMock[],
  bufferGeometries: [] as DisposableMock[],
  orbMaterials: [] as DisposableMock[],
  arcBaseMaterials: [] as DisposableMock[],
  arcClonedMaterials: [] as DisposableMock[],
  modelOriginalMaterials: [] as DisposableMock[],
  modelReplacementMaterials: [] as DisposableMock[],
  modelGeometries: [] as DisposableMock[],
  timers: [] as Array<{ update: ReturnType<typeof vi.fn>; reset: ReturnType<typeof vi.fn>; getElapsed: ReturnType<typeof vi.fn> }>,
  resizeObservers: [] as Array<{ observe: ReturnType<typeof vi.fn>; unobserve: ReturnType<typeof vi.fn>; disconnect: ReturnType<typeof vi.fn>; trigger: (entries: ResizeObserverEntry[]) => void }>,
  loadAsyncCalls: 0,
  loadAsyncImpl: null as null | (() => Promise<{ scene: { scale: { setScalar: ReturnType<typeof vi.fn> }; rotation: { y: number }; position: { y: number }; traverse: (cb: (child: unknown) => void) => void } }>),
  reset() {
    this.rendererCtorThrows = false;
    this.contextLost = false;
    this.elapsedSec = 0;
    this.renderers = [];
    this.composers = [];
    this.renderPasses = [];
    this.bloomPasses = [];
    this.cameras = [];
    this.orbGeometries = [];
    this.bufferGeometries = [];
    this.orbMaterials = [];
    this.arcBaseMaterials = [];
    this.arcClonedMaterials = [];
    this.modelOriginalMaterials = [];
    this.modelReplacementMaterials = [];
    this.modelGeometries = [];
    this.timers = [];
    this.resizeObservers = [];
    this.loadAsyncCalls = 0;
    this.loadAsyncImpl = null;
  },
}));

vi.mock('three', () => {
  class MockVector2 {
    x: number;
    y: number;
    constructor(x = 0, y = 0) {
      this.x = x;
      this.y = y;
    }
  }

  class MockVector3 {
    x = 0;
    y = 0;
    z = 0;
    set = vi.fn((x: number, y: number, z: number) => {
      this.x = x;
      this.y = y;
      this.z = z;
      return this;
    });
    addVectors(a: MockVector3, b: MockVector3) {
      this.x = a.x + b.x;
      this.y = a.y + b.y;
      this.z = a.z + b.z;
      return this;
    }
    multiplyScalar(s: number) {
      this.x *= s;
      this.y *= s;
      this.z *= s;
      return this;
    }
  }

  class MockScene {
    add = vi.fn();
  }

  class MockPerspectiveCamera {
    fov: number;
    aspect: number;
    near: number;
    far: number;
    position = { set: vi.fn() };
    updateProjectionMatrix = vi.fn();
    constructor(fov: number, aspect: number, near: number, far: number) {
      this.fov = fov;
      this.aspect = aspect;
      this.near = near;
      this.far = far;
      threeState.cameras.push(this);
    }
  }

  class MockWebGLRenderer {
    domElement: HTMLCanvasElement;
    setSize = vi.fn();
    setPixelRatio = vi.fn();
    setClearColor = vi.fn();
    dispose = vi.fn();
    forceContextLoss = vi.fn();
    getContext = vi.fn(() => ({
      isContextLost: () => threeState.contextLost,
    }));
    constructor() {
      if (threeState.rendererCtorThrows) {
        throw new Error('WebGL disabled');
      }
      this.domElement = document.createElement('canvas');
      threeState.renderers.push(this);
    }
  }

  class MockAmbientLight {}

  class MockDirectionalLight {
    position = { set: vi.fn() };
  }

  class MockSphereGeometry {
    dispose = vi.fn();
    constructor() {
      threeState.orbGeometries.push(this);
    }
  }

  class MockBufferGeometry {
    dispose = vi.fn();
    setFromPoints = vi.fn();
    constructor() {
      threeState.bufferGeometries.push(this);
    }
  }

  class MockMeshBasicMaterial {
    dispose = vi.fn();
    constructor() {
      threeState.orbMaterials.push(this);
    }
  }

  class MockMeshStandardMaterial {
    dispose = vi.fn();
    constructor() {
      threeState.modelReplacementMaterials.push(this);
    }
  }

  class MockLineBasicMaterial {
    opacity = 0;
    dispose = vi.fn();
    constructor(opts?: { opacity?: number }, isClone = false) {
      this.opacity = opts?.opacity ?? 0;
      if (isClone) {
        threeState.arcClonedMaterials.push(this);
      } else {
        threeState.arcBaseMaterials.push(this);
      }
    }
    clone() {
      return new MockLineBasicMaterial({ opacity: this.opacity }, true);
    }
  }

  class MockMesh {
    geometry: DisposableMock;
    material: DisposableMock | DisposableMock[];
    position = new MockVector3();
    rotation = { y: 0 };
    userData: Record<string, unknown> = {};
    constructor(geometry: DisposableMock, material: DisposableMock | DisposableMock[]) {
      this.geometry = geometry;
      this.material = material;
    }
  }

  class MockLine {
    geometry: DisposableMock;
    material: MockLineBasicMaterial;
    constructor(geometry: DisposableMock, material: MockLineBasicMaterial) {
      this.geometry = geometry;
      this.material = material;
    }
  }

  class MockTimer {
    update = vi.fn();
    reset = vi.fn();
    getElapsed = vi.fn(() => threeState.elapsedSec);
    constructor() {
      threeState.timers.push(this);
    }
  }

  return {
    Scene: MockScene,
    PerspectiveCamera: MockPerspectiveCamera,
    WebGLRenderer: MockWebGLRenderer,
    AmbientLight: MockAmbientLight,
    DirectionalLight: MockDirectionalLight,
    Vector2: MockVector2,
    Vector3: MockVector3,
    SphereGeometry: MockSphereGeometry,
    BufferGeometry: MockBufferGeometry,
    MeshBasicMaterial: MockMeshBasicMaterial,
    MeshStandardMaterial: MockMeshStandardMaterial,
    LineBasicMaterial: MockLineBasicMaterial,
    Mesh: MockMesh,
    Line: MockLine,
    Timer: MockTimer,
  };
});

vi.mock('three/addons/loaders/GLTFLoader.js', () => ({
  GLTFLoader: class MockGLTFLoader {
    loadAsync = vi.fn(() => {
      threeState.loadAsyncCalls += 1;
      if (threeState.loadAsyncImpl) {
        return threeState.loadAsyncImpl();
      }
      return Promise.reject(new Error('No mock gltf configured'));
    });
  },
}));

vi.mock('three/addons/postprocessing/EffectComposer.js', () => ({
  EffectComposer: class MockEffectComposer {
    addPass = vi.fn();
    render = vi.fn();
    setSize = vi.fn();
    dispose = vi.fn();
    constructor() {
      threeState.composers.push(this);
    }
  },
}));

vi.mock('three/addons/postprocessing/RenderPass.js', () => ({
  RenderPass: class MockRenderPass {
    dispose = vi.fn();
    constructor() {
      threeState.renderPasses.push(this);
    }
  },
}));

vi.mock('three/addons/postprocessing/UnrealBloomPass.js', () => ({
  UnrealBloomPass: class MockUnrealBloomPass {
    resolution: MockVector2;
    strength: number;
    radius: number;
    threshold: number;
    dispose = vi.fn();
    constructor(resolution: MockVector2, strength: number, radius: number, threshold: number) {
      this.resolution = resolution;
      this.strength = strength;
      this.radius = radius;
      this.threshold = threshold;
      threeState.bloomPasses.push(this);
    }
  },
}));

import BrainCore from './BrainCore';
import * as THREE from 'three';

interface RafHarness {
  pending: Map<number, FrameRequestCallback>;
  rafSpy: ReturnType<typeof vi.spyOn>;
  cafSpy: ReturnType<typeof vi.spyOn>;
  step: (nowMs: number) => void;
  stepFrames: (timestamps: number[]) => void;
}

function createRafHarness(): RafHarness {
  let nextId = 1;
  const pending = new Map<number, FrameRequestCallback>();
  const rafSpy = vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
    const id = nextId++;
    pending.set(id, cb);
    return id;
  });
  const cafSpy = vi.spyOn(window, 'cancelAnimationFrame').mockImplementation((id) => {
    pending.delete(id);
  });
  const step = (nowMs: number) => {
    const batch = [...pending.entries()];
    pending.clear();
    for (const [, cb] of batch) cb(nowMs);
  };
  const stepFrames = (timestamps: number[]) => {
    for (const ts of timestamps) step(ts);
  };
  return { pending, rafSpy, cafSpy, step, stepFrames };
}

interface ListenerTracker {
  activeCount: (target: EventTarget, type: string) => number;
  everAddedCount: (target: EventTarget, type: string) => number;
  restore: () => void;
}

function createListenerTracker(): ListenerTracker {
  const active = new Map<EventTarget, Map<string, Set<EventListenerOrEventListenerObject>>>();
  const everAdded = new Map<EventTarget, Map<string, number>>();
  const origAdd = EventTarget.prototype.addEventListener;
  const origRemove = EventTarget.prototype.removeEventListener;
  const origWinAddDesc = Object.getOwnPropertyDescriptor(window, 'addEventListener');
  const origWinRemoveDesc = Object.getOwnPropertyDescriptor(window, 'removeEventListener');
  const origWinAdd = window.addEventListener;
  const origWinRemove = window.removeEventListener;

  function recordAdd(target: EventTarget, type: string, listener: EventListenerOrEventListenerObject | null) {
    if (!listener) return;
    let byType = active.get(target);
    if (!byType) {
      byType = new Map();
      active.set(target, byType);
    }
    let set = byType.get(type);
    if (!set) {
      set = new Set();
      byType.set(type, set);
    }
    set.add(listener);

    let counts = everAdded.get(target);
    if (!counts) {
      counts = new Map();
      everAdded.set(target, counts);
    }
    counts.set(type, (counts.get(type) ?? 0) + 1);
  }

  function recordRemove(target: EventTarget, type: string, listener: EventListenerOrEventListenerObject | null) {
    if (!listener) return;
    active.get(target)?.get(type)?.delete(listener);
  }

  EventTarget.prototype.addEventListener = function (
    type: string,
    listener: EventListenerOrEventListenerObject | null,
    options?: boolean | AddEventListenerOptions,
  ) {
    recordAdd(this, type, listener);
    return origAdd.call(this, type, listener, options);
  };

  EventTarget.prototype.removeEventListener = function (
    type: string,
    listener: EventListenerOrEventListenerObject | null,
    options?: boolean | EventListenerOptions,
  ) {
    recordRemove(this, type, listener);
    return origRemove.call(this, type, listener, options);
  };

  Object.defineProperty(window, 'addEventListener', {
    configurable: true,
    writable: true,
    value(
      type: string,
      listener: EventListenerOrEventListenerObject | null,
      options?: boolean | AddEventListenerOptions,
    ) {
      recordAdd(window, type, listener);
      return origWinAdd.call(window, type, listener, options);
    },
  });

  Object.defineProperty(window, 'removeEventListener', {
    configurable: true,
    writable: true,
    value(
      type: string,
      listener: EventListenerOrEventListenerObject | null,
      options?: boolean | EventListenerOptions,
    ) {
      recordRemove(window, type, listener);
      return origWinRemove.call(window, type, listener, options);
    },
  });

  return {
    activeCount(target: EventTarget, type: string) {
      return active.get(target)?.get(type)?.size ?? 0;
    },
    everAddedCount(target: EventTarget, type: string) {
      return everAdded.get(target)?.get(type) ?? 0;
    },
    restore() {
      EventTarget.prototype.addEventListener = origAdd;
      EventTarget.prototype.removeEventListener = origRemove;
      if (origWinAddDesc) {
        Object.defineProperty(window, 'addEventListener', origWinAddDesc);
      } else {
        delete (window as Partial<typeof window>).addEventListener;
      }
      if (origWinRemoveDesc) {
        Object.defineProperty(window, 'removeEventListener', origWinRemoveDesc);
      } else {
        delete (window as Partial<typeof window>).removeEventListener;
      }
    },
  };
}

function makeMockBrainScene() {
  const origMatSingle: DisposableMock = { dispose: vi.fn() };
  const origMatArrayA: DisposableMock = { dispose: vi.fn() };
  const origMatArrayB: DisposableMock = { dispose: vi.fn() };
  threeState.modelOriginalMaterials.push(origMatSingle, origMatArrayA, origMatArrayB);

  const geoA: DisposableMock = { dispose: vi.fn() };
  const geoB: DisposableMock = { dispose: vi.fn() };
  threeState.modelGeometries.push(geoA, geoB);

  const meshSingle = new THREE.Mesh(geoA as never, origMatSingle as never) as unknown as MockMeshNode;
  const meshMulti = new THREE.Mesh(geoB as never, [origMatArrayA, origMatArrayB] as never) as unknown as MockMeshNode;
  const nonMeshChild = { kind: 'group' };

  return {
    scale: { setScalar: vi.fn() },
    rotation: { y: 0 },
    position: { y: 0 },
    traverse(cb: (child: unknown) => void) {
      cb(nonMeshChild);
      cb(meshSingle);
      cb(meshMulti);
    },
  };
}

function createDeferredGltf(): DeferredGltf {
  let resolveFn!: () => void;
  let rejectFn!: (err: unknown) => void;
  const promise = new Promise<ReturnType<typeof makeMockBrainScene> extends infer S ? { scene: S } : never>((resolve, reject) => {
    resolveFn = () => resolve({ scene: makeMockBrainScene() });
    rejectFn = reject;
  });
  return { promise, resolve: resolveFn, reject: rejectFn };
}

async function flushMicrotasks(ticks = 6): Promise<void> {
  await act(async () => {
    for (let i = 0; i < ticks; i++) {
      await Promise.resolve();
    }
  });
}

describe('BrainCore GPU hygiene, lifecycle safety, and RAF throttling', () => {
  let raf: RafHarness;
  let listeners: ListenerTracker;
  let hiddenValue: boolean;
  let hasFocusSpy: ReturnType<typeof vi.spyOn>;
  let clientWidthSpy: ReturnType<typeof vi.spyOn>;
  let clientHeightSpy: ReturnType<typeof vi.spyOn>;
  let originalResizeObserver: typeof globalThis.ResizeObserver | undefined;

  function setDocumentHidden(next: boolean) {
    hiddenValue = next;
    document.dispatchEvent(new Event('visibilitychange'));
  }

  beforeEach(() => {
    threeState.reset();
    hiddenValue = false;
    raf = createRafHarness();
    listeners = createListenerTracker();

    Object.defineProperty(document, 'hidden', {
      configurable: true,
      get: () => hiddenValue,
    });
    hasFocusSpy = vi.spyOn(document, 'hasFocus').mockReturnValue(true);
    clientWidthSpy = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(800);
    clientHeightSpy = vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(600);

    originalResizeObserver = globalThis.ResizeObserver;
    globalThis.ResizeObserver = class MockResizeObserver {
      observe = vi.fn();
      unobserve = vi.fn();
      disconnect = vi.fn();
      callback: ResizeObserverCallback;
      constructor(callback: ResizeObserverCallback) {
        this.callback = callback;
        threeState.resizeObservers.push(this);
      }
      trigger(entries: ResizeObserverEntry[]) {
        this.callback(entries, this as unknown as ResizeObserver);
      }
    } as unknown as typeof ResizeObserver;

    threeState.loadAsyncImpl = async () => ({ scene: makeMockBrainScene() });
  });

  afterEach(() => {
    listeners.restore();
    raf.rafSpy.mockRestore();
    raf.cafSpy.mockRestore();
    hasFocusSpy.mockRestore();
    clientWidthSpy.mockRestore();
    clientHeightSpy.mockRestore();
    if (originalResizeObserver === undefined) {
      delete (globalThis as { ResizeObserver?: typeof ResizeObserver }).ResizeObserver;
    } else {
      globalThis.ResizeObserver = originalResizeObserver;
    }
    vi.restoreAllMocks();
  });

  async function mountAndAwaitModel(options?: { strictMode?: boolean }) {
    const view = render(
      options?.strictMode ? (
        <StrictMode>
          <BrainCore />
        </StrictMode>
      ) : (
        <BrainCore />
      ),
    );
    await waitFor(() => {
      expect(threeState.resizeObservers.length).toBeGreaterThan(0);
      expect(threeState.modelReplacementMaterials.length).toBe(2);
    });
    const hostDiv = view.container.firstElementChild as HTMLDivElement;
    const renderer = threeState.renderers[threeState.renderers.length - 1];
    const composer = threeState.composers[threeState.composers.length - 1];
    const renderPass = threeState.renderPasses[threeState.renderPasses.length - 1];
    const bloomPass = threeState.bloomPasses[threeState.bloomPasses.length - 1];
    const ro = threeState.resizeObservers[threeState.resizeObservers.length - 1];
    return { ...view, hostDiv, renderer, composer, renderPass, bloomPass, ro };
  }

  function expectAllResourcesDisposed(ctx: {
    hostDiv: HTMLDivElement;
    renderer: MockRendererInstance;
    composer: MockComposerInstance;
    renderPass: DisposableMock;
    bloomPass: MockBloomPassInstance;
    ro: { disconnect: ReturnType<typeof vi.fn> };
    expectForceContextLoss: boolean;
  }) {
    expect(ctx.bloomPass.dispose).toHaveBeenCalled();
    expect(ctx.renderPass.dispose).toHaveBeenCalled();
    expect(ctx.composer.dispose).toHaveBeenCalled();
    expect(ctx.renderer.dispose).toHaveBeenCalled();
    if (ctx.expectForceContextLoss) {
      expect(ctx.renderer.forceContextLoss).toHaveBeenCalledTimes(1);
    } else {
      expect(ctx.renderer.forceContextLoss).not.toHaveBeenCalled();
    }

    for (const geo of threeState.orbGeometries) expect(geo.dispose).toHaveBeenCalled();
    for (const mat of threeState.orbMaterials) expect(mat.dispose).toHaveBeenCalled();
    for (const mat of threeState.arcBaseMaterials) expect(mat.dispose).toHaveBeenCalled();
    for (const geo of threeState.bufferGeometries) expect(geo.dispose).toHaveBeenCalled();
    for (const mat of threeState.arcClonedMaterials) expect(mat.dispose).toHaveBeenCalled();
    for (const geo of threeState.modelGeometries) expect(geo.dispose).toHaveBeenCalled();
    for (const mat of threeState.modelOriginalMaterials) expect(mat.dispose).toHaveBeenCalled();
    for (const mat of threeState.modelReplacementMaterials) expect(mat.dispose).toHaveBeenCalled();

    expect(ctx.ro.disconnect).toHaveBeenCalled();
    expect(raf.pending.size).toBe(0);
    expect(ctx.hostDiv.querySelectorAll('canvas').length).toBe(0);
    expect(ctx.renderer.domElement.parentNode).toBeNull();
  }

  it('C1-1: Given BrainCore is mounted, When container resizes, Then onResize updates camera and renderer sizes or bails on 0x0', async () => {
    const ctx = await mountAndAwaitModel();
    const ro = ctx.ro;

    ctx.renderer.setSize.mockClear();
    ctx.composer.setSize.mockClear();
    const camera = threeState.cameras[threeState.cameras.length - 1];
    camera.updateProjectionMatrix.mockClear();

    // Resize to 0x0
    clientWidthSpy.mockReturnValue(0);
    clientHeightSpy.mockReturnValue(0);
    act(() => {
      ro.trigger([]);
    });
    expect(ctx.renderer.setSize).not.toHaveBeenCalled();
    expect(ctx.composer.setSize).not.toHaveBeenCalled();
    expect(camera.updateProjectionMatrix).not.toHaveBeenCalled();

    // Resize to 800x400
    clientWidthSpy.mockReturnValue(800);
    clientHeightSpy.mockReturnValue(400);
    act(() => {
      ro.trigger([]);
    });
    expect(camera.aspect).toBe(2);
    expect(camera.updateProjectionMatrix).toHaveBeenCalledTimes(1);
    expect(ctx.renderer.setSize).toHaveBeenCalledWith(800, 400);
    expect(ctx.composer.setSize).toHaveBeenCalledWith(800, 400);
  });

  it('C1-2: Given BrainCore mounts, When loadAsync rejects, Then it falls back gracefully with zero unhandled rejections, RAF schedules, and composer renders', async () => {
    const rejections: unknown[] = [];
    const onUnhandled = (reason: unknown) => rejections.push(reason);
    process.on('unhandledRejection', onUnhandled);

    try {
      threeState.loadAsyncImpl = () => Promise.reject(new Error('Network Error'));

      const { container } = render(<BrainCore />);
      const hostDiv = container.firstElementChild as HTMLDivElement;

      await waitFor(() => {
        expect(threeState.loadAsyncCalls).toBeGreaterThan(0);
      });
      await flushMicrotasks();

      expect(rejections).toEqual([]);
      expect(hostDiv.querySelectorAll('canvas').length).toBe(1);
      expect(raf.pending.size).toBeGreaterThan(0);

      const composer = threeState.composers[threeState.composers.length - 1];
      composer.render.mockClear();
      raf.stepFrames([1000, 1033]);
      expect(composer.render).toHaveBeenCalled();
    } finally {
      process.off('unhandledRejection', onUnhandled);
    }
  });

  it('C4-1: Given BrainCore mounts, When loadAsync stalls indefinitely, Then RAF runs and renders orbs BEFORE gltf resolves, and unmount cleans up', async () => {
    const d = createDeferredGltf();
    threeState.loadAsyncImpl = () => d.promise;

    const { container, unmount } = render(<BrainCore />);
    const hostDiv = container.firstElementChild as HTMLDivElement;

    await waitFor(() => {
      expect(threeState.loadAsyncCalls).toBeGreaterThan(0);
      expect(threeState.renderers.length).toBeGreaterThan(0);
    });

    expect(hostDiv.querySelectorAll('canvas').length).toBe(1);
    expect(raf.pending.size).toBeGreaterThan(0);

    const composer = threeState.composers[threeState.composers.length - 1];
    composer.render.mockClear();
    raf.stepFrames([1000, 1033]);
    expect(composer.render).toHaveBeenCalled(); // Rendering orbs fallback

    unmount();

    expect(raf.pending.size).toBe(0);
    expect(hostDiv.querySelectorAll('canvas').length).toBe(0);
    const renderer = threeState.renderers[threeState.renderers.length - 1];
    expect(renderer.dispose).toHaveBeenCalled();
    
    // Cleanup pending promise
    d.resolve();
    await flushMicrotasks();
  });

  it('T-6a: Given a mounted BrainCore with loaded glTF model, When unmounted with a healthy WebGL context, Then all GPU resources are disposed, forceContextLoss runs, listeners detach, canvas removes, and RAF stops', async () => {
    const ctx = await mountAndAwaitModel();

    // Original glTF materials (single + array) must be disposed on replacement
    for (const mat of threeState.modelOriginalMaterials) {
      expect(mat.dispose).toHaveBeenCalled();
    }

    // Lifecycle & visibility listeners must be wired while mounted
    expect(listeners.everAddedCount(document, 'visibilitychange')).toBeGreaterThan(0);
    expect(listeners.everAddedCount(window, 'blur')).toBeGreaterThan(0);
    expect(listeners.everAddedCount(window, 'focus')).toBeGreaterThan(0);
    expect(listeners.everAddedCount(ctx.renderer.domElement, 'webglcontextlost')).toBeGreaterThan(0);
    expect(listeners.everAddedCount(ctx.renderer.domElement, 'webglcontextrestored')).toBeGreaterThan(0);

    ctx.unmount();

    expectAllResourcesDisposed({ ...ctx, expectForceContextLoss: true });
    expect(listeners.activeCount(document, 'visibilitychange')).toBe(0);
    expect(listeners.activeCount(window, 'blur')).toBe(0);
    expect(listeners.activeCount(window, 'focus')).toBe(0);
    expect(listeners.activeCount(ctx.renderer.domElement, 'webglcontextlost')).toBe(0);
    expect(listeners.activeCount(ctx.renderer.domElement, 'webglcontextrestored')).toBe(0);
  });

  it('T-6b: Given BrainCore loses its WebGL context before unmount, When unmounted, Then forceContextLoss is skipped while all other GPU resources are still disposed', async () => {
    const ctx = await mountAndAwaitModel();
    threeState.contextLost = true;

    ctx.unmount();

    expectAllResourcesDisposed({ ...ctx, expectForceContextLoss: false });
  });

  it('T-7: Given React StrictMode mounts BrainCore while /brain.glb is pending, When unmounted before loadAsync resolves and the download finishes afterwards, Then zero canvases, renderers, ResizeObservers, or RAF loops leak', async () => {
    const rejections: unknown[] = [];
    const onUnhandled = (reason: unknown) => rejections.push(reason);
    process.on('unhandledRejection', onUnhandled);

    try {
      const deferreds: DeferredGltf[] = [];
      threeState.loadAsyncImpl = () => {
        const d = createDeferredGltf();
        deferreds.push(d);
        return d.promise;
      };

      const { container, unmount } = render(
        <StrictMode>
          <BrainCore />
        </StrictMode>,
      );
      const hostDiv = container.firstElementChild as HTMLDivElement;

      await waitFor(() => {
        expect(threeState.loadAsyncCalls).toBeGreaterThan(0);
        expect(threeState.renderers.length).toBeGreaterThan(0);
      });

      unmount();

      for (const d of deferreds) d.resolve();
      await flushMicrotasks();

      expect(rejections).toEqual([]);
      expect(hostDiv.querySelectorAll('canvas').length).toBe(0);
      expect(document.querySelectorAll('canvas').length).toBe(0);
      expect(threeState.renderers.length).toBeGreaterThan(0);
      for (const renderer of threeState.renderers) {
        expect(renderer.dispose).toHaveBeenCalled();
        expect(renderer.domElement.parentNode).toBeNull();
      }
      for (const ro of threeState.resizeObservers) {
        expect(ro.disconnect).toHaveBeenCalled();
      }
      expect(raf.pending.size).toBe(0);
    } finally {
      process.off('unhandledRejection', onUnhandled);
    }
  });

  it('T-8a: Given WebGLRenderer constructor throws because WebGL is disabled, When BrainCore mounts, Then initialization fails silently with zero unhandled rejections and no canvas', async () => {
    const rejections: unknown[] = [];
    const onUnhandled = (reason: unknown) => rejections.push(reason);
    process.on('unhandledRejection', onUnhandled);

    try {
      threeState.rendererCtorThrows = true;
      const { container } = render(<BrainCore />);
      const hostDiv = container.firstElementChild as HTMLDivElement;

      await flushMicrotasks();

      expect(rejections).toEqual([]);
      expect(hostDiv.querySelectorAll('canvas').length).toBe(0);
      expect(raf.pending.size).toBe(0);
    } finally {
      process.off('unhandledRejection', onUnhandled);
    }
  });

  it('T-8b: Given a 0x0 container, When BrainCore initializes, Then camera aspect, renderer size, and bloom pass resolution are clamped to >= 1', async () => {
    clientWidthSpy.mockReturnValue(0);
    clientHeightSpy.mockReturnValue(0);

    await mountAndAwaitModel();

    const camera = threeState.cameras[threeState.cameras.length - 1];
    const renderer = threeState.renderers[threeState.renderers.length - 1];
    const bloomPass = threeState.bloomPasses[threeState.bloomPasses.length - 1];

    expect(Number.isFinite(camera.aspect)).toBe(true);
    expect(camera.aspect).toBe(1);
    expect(renderer.setSize).toHaveBeenCalledWith(1, 1);
    expect(bloomPass.resolution.x).toBeGreaterThanOrEqual(1);
    expect(bloomPass.resolution.y).toBeGreaterThanOrEqual(1);
  });

  it('T-9a: Given BrainCore is animating on a 60Hz loop, When frames arrive under 30ms apart, Then composer.render skips <30ms frames without resetting the accumulator', async () => {
    const ctx = await mountAndAwaitModel();
    expect(raf.pending.size).toBeGreaterThan(0);

    raf.stepFrames([1000, 1016, 1033, 1049, 1066]);

    expect(ctx.composer.render).toHaveBeenCalledTimes(2);
  });

  it('T-9b: Given BrainCore is animating, When document becomes hidden, Then RAF cancels immediately; When visible again, Then animation resumes cleanly', async () => {
    const ctx = await mountAndAwaitModel();
    expect(raf.pending.size).toBeGreaterThan(0);

    setDocumentHidden(true);
    expect(raf.pending.size).toBe(0);

    setDocumentHidden(false);
    expect(raf.pending.size).toBeGreaterThan(0);

    ctx.composer.render.mockClear();
    raf.stepFrames([2000, 2033]);
    expect(ctx.composer.render).toHaveBeenCalledTimes(1);
  });

  it('T-9c: Given BrainCore is animating, When window blurs, Then RAF cancels immediately; When window focuses again, Then animation resumes cleanly', async () => {
    const ctx = await mountAndAwaitModel();
    expect(raf.pending.size).toBeGreaterThan(0);

    window.dispatchEvent(new Event('blur'));
    expect(raf.pending.size).toBe(0);

    window.dispatchEvent(new Event('focus'));
    expect(raf.pending.size).toBeGreaterThan(0);

    ctx.composer.render.mockClear();
    raf.stepFrames([2000, 2033]);
    expect(ctx.composer.render).toHaveBeenCalledTimes(1);
  });

  it('T-9d: Given BrainCore is animating, When webglcontextlost fires on the canvas, Then preventDefault is called and RAF cancels immediately; When webglcontextrestored fires, Then animation resumes cleanly', async () => {
    const ctx = await mountAndAwaitModel();
    expect(raf.pending.size).toBeGreaterThan(0);

    const lostEvent = new Event('webglcontextlost', { cancelable: true });
    ctx.renderer.domElement.dispatchEvent(lostEvent);
    expect(lostEvent.defaultPrevented).toBe(true);
    expect(raf.pending.size).toBe(0);

    ctx.renderer.domElement.dispatchEvent(new Event('webglcontextrestored'));
    expect(raf.pending.size).toBeGreaterThan(0);

    ctx.composer.render.mockClear();
    raf.stepFrames([2000, 2033]);
    expect(ctx.composer.render).toHaveBeenCalledTimes(1);
  });

  it('T-9e: Given document is unfocused at mount time, When BrainCore finishes initializing, Then no RAF frame is scheduled until window gains focus', async () => {
    hasFocusSpy.mockReturnValue(false);

    await mountAndAwaitModel();
    expect(raf.pending.size).toBe(0);

    window.dispatchEvent(new Event('focus'));
    expect(raf.pending.size).toBeGreaterThan(0);
  });

  it('responds to live prefers-reduced-motion media query change events and detaches on unmount', async () => {
    const listenersMap = new Set<(e: MediaQueryListEvent) => void>();
    const origMatchMedia = window.matchMedia;
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: vi.fn(() => ({
        matches: false,
        media: '(prefers-reduced-motion: reduce)',
        addEventListener: (_: string, cb: (e: MediaQueryListEvent) => void) => listenersMap.add(cb),
        removeEventListener: (_: string, cb: (e: MediaQueryListEvent) => void) => listenersMap.delete(cb),
      })),
    });
    try {
      const ctx = await mountAndAwaitModel();
      expect(listenersMap.size).toBe(1);
      expect(raf.pending.size).toBeGreaterThan(0);

      for (const cb of listenersMap) cb({ matches: true } as MediaQueryListEvent);
      expect(raf.pending.size).toBe(0);

      for (const cb of listenersMap) cb({ matches: false } as MediaQueryListEvent);
      expect(raf.pending.size).toBeGreaterThan(0);

      ctx.unmount();
      expect(listenersMap.size).toBe(0);
    } finally {
      Object.defineProperty(window, 'matchMedia', {
        configurable: true,
        writable: true,
        value: origMatchMedia,
      });
    }
  });
});
