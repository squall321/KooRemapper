// K파일 3D 뷰어의 three.js 칸 — 덱 표면(KRSM) 한두 겹을 파트별로 칠하고 숨기기 · 속 보기 · 자르는 평면 · 단면선 · 누르면 파트
import { useEffect, useRef, type MutableRefObject } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type { SurfPart } from '@/shared/api/types'
import type { Krsm, Plane, Vec3 } from './meshView'
import { release } from './threeUtil'

export interface ViewLayer {
  key: string                     // 'a' · 'b' · 'a:detail' …
  krsm: Krsm
  parts: SurfPart[]               // first_triangle 오름차순(바이너리가 파트 순으로 낸다)
  offset: Vec3                    // 두 번째 덱을 옮겨 겹칠 때(중심 맞추기)
  colorOf: (pid: number) => string
  hidden: Set<number>
  skip?: Set<number>              // 이 겹에서 그리지 않는 파트(자세한 겹이 대신 그린다)
  faint?: boolean                 // 두 번째 덱 — 살짝 비친다
}
export interface SectionLines { key: string; offset: Vec3; dashed: boolean; segs: Map<number, Float32Array>; colorOf: (pid: number) => string }

interface Props {
  layers: ViewLayer[]
  focus: { key: string; pid: number } | null
  xray: boolean
  clip: Plane | null
  sections: SectionLines[]
  frame: number                   // 올리면 다시 맞춘다 — focus 가 있으면 그 파트, 없으면 전부
  viewDir: MutableRefObject<Vec3> // 지금 보는 방향(카메라 → 중심) — 「보는 방향」 단면이 읽는다
  onPick: (key: string, pid: number | null, elemId: number | null) => void
  height?: number
}

const XRAY = 0.12
const FAINT = 0.55

interface Built { mesh: THREE.Mesh; mats: THREE.MeshLambertMaterial[]; pids: number[]; starts: number[] }
interface Stage {
  renderer: THREE.WebGLRenderer
  scene: THREE.Scene
  camera: THREE.PerspectiveCamera
  controls: OrbitControls
  built: Map<string, { krsm: Krsm; b: Built }>
  lines: THREE.Group
  render: () => void
}

/** 삼각형 번호 → 그 파트의 자리(시작 삼각형 배열에서 이분 찾기). */
function partIndex(starts: number[], t: number): number {
  let lo = 0, hi = starts.length - 1, ans = -1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (starts[mid] <= t) { ans = mid; lo = mid + 1 } else hi = mid - 1
  }
  return ans
}

function build(layer: ViewLayer): Built {
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(layer.krsm.positions, 3))
  g.setIndex(new THREE.BufferAttribute(layer.krsm.indices, 1))
  const mats: THREE.MeshLambertMaterial[] = []
  const pids: number[] = [], starts: number[] = []
  for (const p of layer.parts) {
    if (!p.triangle_count) continue
    g.addGroup(p.first_triangle * 3, p.triangle_count * 3, mats.length)
    mats.push(new THREE.MeshLambertMaterial({ color: new THREE.Color().setStyle(layer.colorOf(p.pid), THREE.SRGBColorSpace),
      side: THREE.DoubleSide, flatShading: true, transparent: true }))
    pids.push(p.pid)
    starts.push(p.first_triangle)
  }
  g.computeBoundingBox()
  g.computeBoundingSphere()
  return { mesh: new THREE.Mesh(g, mats), mats, pids, starts }
}

/** 고른 파트(없으면 전부)의 bbox 로 카메라를 맞춘다 — 지금 보는 방향은 그대로, 거리만. 맞출 것이 없으면 false. */
function frameTo(st: Stage, layers: ViewLayer[], focus: { key: string; pid: number } | null): boolean {
  const box = new THREE.Box3()
  for (const l of layers) {
    if (!st.built.has(l.key)) continue
    const off = new THREE.Vector3(...l.offset)
    const parts = focus && focus.key === l.key ? l.parts.filter((p) => p.pid === focus.pid) : focus ? [] : l.parts
    for (const p of parts) {
      if (p.bbox_min && p.bbox_max) {
        box.expandByPoint(new THREE.Vector3(...p.bbox_min).add(off))
        box.expandByPoint(new THREE.Vector3(...p.bbox_max).add(off))
      }
    }
  }
  if (box.isEmpty()) return false
  const size = box.getSize(new THREE.Vector3()).length() || 1
  const center = box.getCenter(new THREE.Vector3())
  const dir = st.camera.position.clone().sub(st.controls.target)
  if (dir.lengthSq() < 1e-12) dir.set(1, -1, 0.7)
  st.camera.near = size / 2000
  st.camera.far = size * 200
  st.camera.updateProjectionMatrix()
  st.controls.target.copy(center)
  st.camera.position.copy(center.clone().add(dir.normalize().multiplyScalar(size * 1.6)))
  st.controls.update()
  st.render()
  return true
}

export default function MeshViewer3D({ layers, focus, xray, clip, sections, frame, viewDir, onPick, height = 520 }: Props) {
  const hostRef = useRef<HTMLDivElement>(null)
  const stRef = useRef<Stage | null>(null)
  const layersRef = useRef(layers)
  layersRef.current = layers
  const clipRef = useRef(clip)
  clipRef.current = clip
  const pickRef = useRef(onPick)
  pickRef.current = onPick
  const focusRef = useRef(focus)
  focusRef.current = focus
  const pendingFrame = useRef(true)   // 맞출 것이 아직 없으면(표면이 늦게 온다) 겹이 지어진 뒤 맞춘다 — 처음 열 때도

  // 한 번 — 렌더러 · 장면 · 빛 · 카메라 · 조작 · 고르기
  useEffect(() => {
    const host = hostRef.current!
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
    renderer.setClearColor(0xffffff, 1)
    renderer.localClippingEnabled = true
    host.appendChild(renderer.domElement)
    const scene = new THREE.Scene()
    // 빛 — three r155+ 는 물리 단위라 바탕빛 ≈ 0.76π 로 칠한 색에 가깝게(CadViewer3D 와 같다)
    scene.add(new THREE.AmbientLight(0xffffff, 2.4))
    const sun = new THREE.DirectionalLight(0xffffff, 1.0)
    scene.add(sun)
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 1e6)
    camera.up.set(0, 0, 1)
    const controls = new OrbitControls(camera, renderer.domElement)
    const lines = new THREE.Group()
    scene.add(lines)
    const tmp = new THREE.Vector3()
    const render = () => {
      sun.position.copy(camera.position)
      camera.getWorldDirection(tmp)
      viewDir.current = [tmp.x, tmp.y, tmp.z]
      renderer.render(scene, camera)
    }
    controls.addEventListener('change', render)
    const st: Stage = { renderer, scene, camera, controls, built: new Map(), lines, render }
    stRef.current = st
    const resize = () => {
      const w = host.clientWidth || 640
      renderer.setSize(w, height)
      camera.aspect = w / height
      camera.updateProjectionMatrix()
      render()
    }
    const ro = new ResizeObserver(resize)
    ro.observe(host)
    resize()

    let down: { x: number; y: number } | null = null
    const onDown = (e: PointerEvent) => { down = { x: e.clientX, y: e.clientY } }
    const onUp = (e: PointerEvent) => {
      if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) { down = null; return }
      down = null
      const rect = renderer.domElement.getBoundingClientRect()
      const ray = new THREE.Raycaster()
      ray.setFromCamera(new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1), camera)
      const cp = clipRef.current
      let best: { dist: number; key: string; pid: number; elem: number } | null = null
      for (const [key, { krsm, b }] of st.built) {
        for (const h of ray.intersectObject(b.mesh, false)) {
          if (h.faceIndex == null) continue
          // 잘려 나간 쪽 · 숨긴 파트 · 비친 파트는 고르지 않는다
          if (cp && cp.n[0] * h.point.x + cp.n[1] * h.point.y + cp.n[2] * h.point.z > cp.d + 1e-9) continue
          const k = partIndex(b.starts, h.faceIndex)
          const mat = b.mats[k]
          if (k < 0 || !mat.visible || mat.opacity < 0.5) continue
          if (!best || h.distance < best.dist) best = { dist: h.distance, key, pid: b.pids[k], elem: krsm.elemIds[h.faceIndex] }
          break
        }
      }
      pickRef.current(best?.key ?? '', best?.pid ?? null, best?.elem ?? null)
    }
    renderer.domElement.addEventListener('pointerdown', onDown)
    renderer.domElement.addEventListener('pointerup', onUp)
    return () => {
      ro.disconnect()
      renderer.domElement.removeEventListener('pointerdown', onDown)
      renderer.domElement.removeEventListener('pointerup', onUp)
      controls.dispose()
      scene.traverse(release)
      renderer.dispose()
      host.removeChild(renderer.domElement)
      stRef.current = null
    }
  }, [height, viewDir])

  // 겹 — 표면이 바뀐 겹만 다시 짓는다(같은 Krsm 이면 그대로)
  const sig = layers.map((l) => l.key).join('|')
  useEffect(() => {
    const st = stRef.current
    if (!st) return
    const want = new Map(layersRef.current.map((l) => [l.key, l]))
    for (const [key, v] of st.built) {
      if (want.get(key)?.krsm !== v.krsm) {
        st.scene.remove(v.b.mesh)
        release(v.b.mesh)
        st.built.delete(key)
      }
    }
    let added = false
    for (const l of want.values()) {
      if (!st.built.has(l.key)) {
        const b = build(l)
        st.scene.add(b.mesh)
        st.built.set(l.key, { krsm: l.krsm, b })
        added = true
      }
    }
    if (added && pendingFrame.current) pendingFrame.current = !frameTo(st, layersRef.current, focusRef.current)
    st.render()
  }, [sig, layers])

  // 칠 · 숨기기 · 속 보기 · 자르는 평면 · 옮김
  useEffect(() => {
    const st = stRef.current
    if (!st) return
    const planes = clip ? [new THREE.Plane(new THREE.Vector3(-clip.n[0], -clip.n[1], -clip.n[2]), clip.d)] : []
    for (const l of layers) {
      const v = st.built.get(l.key)
      if (!v) continue
      v.b.mesh.position.set(...l.offset)
      v.b.pids.forEach((pid, i) => {
        const m = v.b.mats[i]
        const isFocus = !!focus && focus.key === l.key && focus.pid === pid
        m.visible = !l.hidden.has(pid) && !l.skip?.has(pid)
        m.opacity = xray && focus && !isFocus ? XRAY : (l.faint ? FAINT : 1)
        m.depthWrite = m.opacity >= 1
        // 평면 수가 바뀔 때만 셰이더를 다시 엮는다 — 값은 그릴 때마다 읽힌다(파트가 수천이면 매번 엮기가 느리다)
        const recompile = (m.clippingPlanes?.length ?? 0) !== planes.length
        m.clippingPlanes = planes
        m.color.setStyle(l.colorOf(pid), THREE.SRGBColorSpace)
        if (recompile) m.needsUpdate = true
      })
    }
    st.render()
  }, [layers, focus, xray, clip])

  // 단면선 — 평면 위에 파트 색(두 번째 덱은 점선)
  useEffect(() => {
    const st = stRef.current
    if (!st) return
    for (const c of [...st.lines.children]) {
      st.lines.remove(c)
      release(c)
    }
    for (const s of sections) {
      for (const [pid, seg] of s.segs) {
        const g = new THREE.BufferGeometry()
        g.setAttribute('position', new THREE.BufferAttribute(seg, 3))
        const color = new THREE.Color().setStyle(s.colorOf(pid), THREE.SRGBColorSpace).multiplyScalar(0.55)
        const mat = s.dashed ? new THREE.LineDashedMaterial({ color, dashSize: 1, gapSize: 0.6 }) : new THREE.LineBasicMaterial({ color })
        const ln = new THREE.LineSegments(g, mat)
        if (s.dashed) {
          ln.computeLineDistances()
          const r = g.boundingSphere?.radius ?? (g.computeBoundingSphere(), g.boundingSphere?.radius ?? 1)
          ;(mat as THREE.LineDashedMaterial).dashSize = (mat as THREE.LineDashedMaterial).gapSize = Math.max(r / 60, 1e-6)
        }
        ln.position.set(...s.offset)
        st.lines.add(ln)
      }
    }
    st.render()
  }, [sections])

  // 카메라 맞추기 — 고른 파트 또는 전부. 맞출 것이 아직 없으면 미뤘다가 겹이 지어지면 맞춘다
  useEffect(() => {
    const st = stRef.current
    if (!st) return
    pendingFrame.current = !frameTo(st, layersRef.current, focusRef.current)
  }, [frame])

  return <div ref={hostRef} className="w-full border border-border rounded overflow-hidden" style={{ cursor: 'grab', height }} />
}
