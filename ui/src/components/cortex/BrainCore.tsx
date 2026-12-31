// BlackBoard/ui/src/components/cortex/BrainCore.tsx
// @ai-rules:
// 1. [Pattern]: Three.js canvas as background layer (z-0) behind Sigma graph (z-10).
// 2. [Constraint]: Uses alpha:true for transparent background so Sigma nodes render on top.
// 3. [Gotcha]: Four concurrent WebGL contexts (3 Sigma + 1 Three.js). Dispose all GPU resources, call forceContextLoss() only when context is not already lost, and pause RAF when hidden, unfocused, or context-lost.
// 4. [Pattern]: Uses THREE.Timer (not deprecated Clock) -- call timer.update() before timer.getElapsed().
// 5. [Pattern]: brain.glb loaded from /brain.glb (public dir). Fallback: orbs only.
// 6. [Gotcha]: Uses ResizeObserver (not window resize) so sidebar collapse/expand triggers reflow.
import { useEffect, useRef, type FC } from 'react';

const MIN_FRAME_INTERVAL_MS = 30;

interface Disposable {
  dispose?: () => void;
}

interface RendererLike extends Disposable {
  domElement: HTMLCanvasElement;
  forceContextLoss?: () => void;
  getContext?: () => { isContextLost?: () => boolean } | null;
}

interface Object3DLike {
  traverse: (cb: (child: unknown) => void) => void;
}

function disposeMaterial(material: unknown): void {
  if (Array.isArray(material)) {
    for (const item of material) {
      if (item && typeof (item as Disposable).dispose === 'function') {
        (item as Disposable).dispose?.();
      }
    }
    return;
  }
  if (material && typeof (material as Disposable).dispose === 'function') {
    (material as Disposable).dispose?.();
  }
}

function disposeObject3D(root: Object3DLike): void {
  root.traverse((child) => {
    if (!child || typeof child !== 'object') return;
    const node = child as { geometry?: Disposable; material?: unknown };
    if (node.geometry && typeof node.geometry.dispose === 'function') {
      node.geometry.dispose();
    }
    if (node.material !== undefined) {
      disposeMaterial(node.material);
    }
  });
}

const BrainCore: FC<{ className?: string }> = ({ className }) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let disposed = false;
    let cleanedUp = false;
    let contextLost = false;
    let isFocused = typeof document.hasFocus === 'function' ? document.hasFocus() : true;
    let animId: number | null = null;
    let lastFrameMs: number | null = null;
    const mq =
      typeof window !== 'undefined' && typeof window.matchMedia === 'function'
        ? window.matchMedia('(prefers-reduced-motion: reduce)')
        : null;
    let reducedMotion = Boolean(mq?.matches);

    let renderer: RendererLike | null = null;
    let composer: Disposable | null = null;
    let renderPass: Disposable | null = null;
    let bloomPass: Disposable | null = null;
    let orbGeo: Disposable | null = null;
    let orbMat: Disposable | null = null;
    let arcBaseMat: Disposable | null = null;
    const arcs: Array<{ geometry?: Disposable; material?: unknown }> = [];
    let brainModel: Object3DLike | null = null;
    let timer: (Disposable & { reset?: () => void }) | null = null;
    let ro: ResizeObserver | null = null;
    let detachListeners: (() => void) | null = null;

    const stopRaf = () => {
      if (animId !== null) {
        cancelAnimationFrame(animId);
        animId = null;
      }
      lastFrameMs = null;
    };

    const disposeAll = () => {
      disposed = true;
      if (cleanedUp) return;
      cleanedUp = true;

      stopRaf();
      ro?.disconnect();
      ro = null;

      detachListeners?.();
      detachListeners = null;

      orbGeo?.dispose?.();
      orbGeo = null;
      orbMat?.dispose?.();
      orbMat = null;
      arcBaseMat?.dispose?.();
      arcBaseMat = null;

      for (const arc of arcs) {
        arc.geometry?.dispose?.();
        disposeMaterial(arc.material);
      }
      arcs.length = 0;

      if (brainModel) {
        disposeObject3D(brainModel);
        brainModel = null;
      }

      bloomPass?.dispose?.();
      bloomPass = null;
      renderPass?.dispose?.();
      renderPass = null;
      composer?.dispose?.();
      composer = null;

      if (renderer) {
        const gl = renderer.getContext?.();
        const canForceLoss = gl && typeof gl.isContextLost === 'function' ? !gl.isContextLost() : Boolean(gl);
        renderer.dispose?.();
        if (canForceLoss) {
          renderer.forceContextLoss?.();
        }
        renderer.domElement.remove();
        renderer = null;
      }

      timer?.dispose?.();
      timer = null;
    };

    (async () => {
      try {
        const THREE = await import('three');
        if (disposed) {
          disposeAll();
          return;
        }
        const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
        if (disposed) {
          disposeAll();
          return;
        }
        const { EffectComposer } = await import('three/addons/postprocessing/EffectComposer.js');
        if (disposed) {
          disposeAll();
          return;
        }
        const { RenderPass } = await import('three/addons/postprocessing/RenderPass.js');
        if (disposed) {
          disposeAll();
          return;
        }
        const { UnrealBloomPass } = await import('three/addons/postprocessing/UnrealBloomPass.js');
        if (disposed) {
          disposeAll();
          return;
        }

        const w = Math.max(1, container.clientWidth);
        const h = Math.max(1, container.clientHeight);

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(50, w / h, 0.1, 100);
        camera.position.set(0, 1.8, 6.5);

        const webglRenderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        renderer = webglRenderer;
        webglRenderer.setSize(w, h);
        webglRenderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        webglRenderer.setClearColor(0x000000, 0);
        container.appendChild(webglRenderer.domElement);

        // Lighting
        scene.add(new THREE.AmbientLight(0xffffff, 0.4));
        const light1 = new THREE.DirectionalLight(0x22d3ee, 2.5);
        light1.position.set(5, 5, -5);
        scene.add(light1);
        const light2 = new THREE.DirectionalLight(0x3b82f6, 1.5);
        light2.position.set(-5, -5, 5);
        scene.add(light2);

        // Bloom
        const effectComposer = new EffectComposer(webglRenderer);
        composer = effectComposer;
        const rPass = new RenderPass(scene, camera);
        renderPass = rPass;
        effectComposer.addPass(rPass);
        const bPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.8, 0.4, 0.2);
        bloomPass = bPass;
        effectComposer.addPass(bPass);

        // Swarm orbs
        const orbs: InstanceType<typeof THREE.Mesh>[] = [];
        const sphereGeo = new THREE.SphereGeometry(0.03, 12, 12);
        orbGeo = sphereGeo;
        const sphereMat = new THREE.MeshBasicMaterial({ color: 0x22d3ee });
        orbMat = sphereMat;
        for (let i = 0; i < 60; i++) {
          const orb = new THREE.Mesh(sphereGeo, sphereMat);
          const radius = 1.5 + Math.random() * 2;
          const theta = Math.random() * Math.PI * 2;
          const phi = Math.acos(Math.random() * 2 - 1);
          orb.position.set(
            radius * Math.sin(phi) * Math.cos(theta),
            radius * Math.sin(phi) * Math.sin(theta),
            radius * Math.cos(phi),
          );
          orb.userData = { angle: theta, speed: 0.003 + Math.random() * 0.01, radius, yOff: orb.position.y };
          scene.add(orb);
          orbs.push(orb);
        }

        // Lightning arcs
        const baseArcMat = new THREE.LineBasicMaterial({ color: 0xa5f3fc, transparent: true, opacity: 0 });
        arcBaseMat = baseArcMat;
        const arcLines: InstanceType<typeof THREE.Line>[] = [];
        for (let i = 0; i < 4; i++) {
          const line = new THREE.Line(new THREE.BufferGeometry(), baseArcMat.clone());
          scene.add(line);
          arcLines.push(line);
          arcs.push(line);
        }

        // Load brain model
        const loader = new GLTFLoader();
        let loadedBrain: InstanceType<typeof THREE.Object3D> | null = null;
        const frameTimer = new THREE.Timer();
        timer = frameTimer as Disposable & { reset?: () => void };

        const animate = (now: number) => {
          animId = null;
          if (disposed || contextLost || document.hidden || !isFocused) {
            stopRaf();
            return;
          }
          if (lastFrameMs === null) {
            lastFrameMs = now;
            animId = requestAnimationFrame(animate);
            return;
          }
          if (now - lastFrameMs < MIN_FRAME_INTERVAL_MS) {
            animId = requestAnimationFrame(animate);
            return;
          }
          lastFrameMs = now;

          frameTimer.update();
          const t = frameTimer.getElapsed();

          if (loadedBrain) {
            loadedBrain.rotation.y += 0.002;
            loadedBrain.position.y = Math.sin(t * 1.5) * 0.15;
          }

          for (const orb of orbs) {
            orb.userData.angle += orb.userData.speed;
            orb.position.x = Math.cos(orb.userData.angle) * orb.userData.radius;
            orb.position.z = Math.sin(orb.userData.angle) * orb.userData.radius;
            orb.position.y = orb.userData.yOff + Math.sin(t * 2 + orb.userData.angle) * 0.2;
          }

          for (const arc of arcLines) {
            const mat = arc.material as InstanceType<typeof THREE.LineBasicMaterial>;
            if (Math.random() > 0.98 && mat.opacity <= 0) {
              const a = orbs[Math.floor(Math.random() * orbs.length)].position;
              const b = orbs[Math.floor(Math.random() * orbs.length)].position;
              const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
              mid.x += (Math.random() - 0.5) * 0.5;
              mid.y += (Math.random() - 0.5) * 0.5;
              mid.z += (Math.random() - 0.5) * 0.5;
              arc.geometry.setFromPoints([a, mid, b]);
              mat.opacity = 0.8;
            } else if (mat.opacity > 0) {
              mat.opacity -= 0.04;
            }
          }

          effectComposer.render();

          if (!disposed && !contextLost && !document.hidden && isFocused && animId === null) {
            animId = requestAnimationFrame(animate);
          }
        };

        const renderStaticFrame = () => {
          if (disposed || contextLost) return;
          effectComposer.render();
        };

        const startRaf = () => {
          if (reducedMotion) {
            renderStaticFrame();
            return;
          }
          if (disposed || contextLost || document.hidden || !isFocused || animId !== null) return;
          animId = requestAnimationFrame(animate);
        };

        const onVisibilityChange = () => {
          if (document.hidden) {
            stopRaf();
          } else {
            timer?.reset?.();
            startRaf();
          }
        };

        const onBlur = () => {
          isFocused = false;
          stopRaf();
        };

        const onFocus = () => {
          isFocused = true;
          timer?.reset?.();
          startRaf();
        };

        const onContextLost = (event: Event) => {
          event.preventDefault();
          contextLost = true;
          stopRaf();
        };

        const onContextRestored = () => {
          contextLost = false;
          timer?.reset?.();
          startRaf();
        };

        const onMotionChange = (e: MediaQueryListEvent) => {
          reducedMotion = e.matches;
          if (reducedMotion) {
            stopRaf();
            renderStaticFrame();
          } else {
            timer?.reset?.();
            startRaf();
          }
        };

        const canvas = webglRenderer.domElement;
        document.addEventListener('visibilitychange', onVisibilityChange);
        window.addEventListener('blur', onBlur);
        window.addEventListener('focus', onFocus);
        canvas.addEventListener('webglcontextlost', onContextLost);
        canvas.addEventListener('webglcontextrestored', onContextRestored);
        mq?.addEventListener?.('change', onMotionChange);

        detachListeners = () => {
          document.removeEventListener('visibilitychange', onVisibilityChange);
          window.removeEventListener('blur', onBlur);
          window.removeEventListener('focus', onFocus);
          canvas.removeEventListener('webglcontextlost', onContextLost);
          canvas.removeEventListener('webglcontextrestored', onContextRestored);
          mq?.removeEventListener?.('change', onMotionChange);
        };

        const onResize = () => {
          if (disposed) return;
          const nw = container.clientWidth;
          const nh = container.clientHeight;
          if (nw === 0 || nh === 0) return;
          camera.aspect = nw / nh;
          camera.updateProjectionMatrix();
          webglRenderer.setSize(nw, nh);
          effectComposer.setSize(nw, nh);
          if (reducedMotion) renderStaticFrame();
        };

        ro = new ResizeObserver(onResize);
        ro.observe(container);

        startRaf();

        try {
          const gltf = await loader.loadAsync('/brain.glb');
          if (disposed) {
            disposeObject3D(gltf.scene);
            disposeAll();
            return;
          }
          loadedBrain = gltf.scene;
          brainModel = loadedBrain;
          loadedBrain.traverse((child) => {
            if (child instanceof THREE.Mesh) {
              disposeMaterial(child.material);
              child.material = new THREE.MeshStandardMaterial({
                color: 0x0891b2,
                transparent: true,
                opacity: 0.35,
                roughness: 0.2,
                metalness: 0.5,
              });
            }
          });
          loadedBrain.scale.setScalar(1.0);
          scene.add(loadedBrain);
          if (reducedMotion) renderStaticFrame();
        } catch {
          // brain.glb not available -- render orbs only
        }

        if (disposed) {
          disposeAll();
          return;
        }
      } catch {
        disposeAll();
      }
    })();

    return disposeAll;
  }, []);

  return (
    <div
      ref={containerRef}
      className={`absolute inset-0 pointer-events-none ${className ?? ''}`}
      style={{ zIndex: 0 }}
    />
  );
};

export default BrainCore;
