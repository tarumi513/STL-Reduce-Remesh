import os
import io
import time
import math
import base64
import numpy as np
import streamlit as st
import streamlit.components.v1 as components
import trimesh
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# -----------------------------------------------------------------------------
# ページ設定
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="STL メッシュ削減・QEMリメッシュツール",
    page_icon="🧊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# -----------------------------------------------------------------------------
# スタイル定義 (CSS)
# -----------------------------------------------------------------------------
st.markdown("""
<style>
    /* メインコンテナのパディング調整 */
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1400px;
    }
    
    /* カードデザイン */
    .stat-card {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.7), rgba(15, 23, 42, 0.8));
        border: 1px solid rgba(59, 130, 246, 0.2);
        border-radius: 12px;
        padding: 1.25rem;
        margin-bottom: 1rem;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
        backdrop-filter: blur(8px);
    }
    .stat-title {
        color: #94A3B8;
        font-size: 0.85rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 0.3rem;
    }
    .stat-value {
        color: #F8FAFC;
        font-size: 1.6rem;
        font-weight: 700;
    }
    .stat-sub {
        color: #38BDF8;
        font-size: 0.85rem;
        margin-top: 0.2rem;
    }
    .stat-highlight {
        color: #4ADE80;
        font-size: 1.6rem;
        font-weight: 700;
    }
    .stat-reduction {
        color: #F43F5E;
        font-weight: 700;
    }
    
    /* ボタンのホバーアニメーション */
    div.stButton > button {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s ease-in-out;
    }
    div.stButton > button:hover {
        transform: translateY(-2rem);
        box-shadow: 0 4px 12px rgba(59, 130, 246, 0.3);
    }
    
    /* Streamlit要素の非表示設定 */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# ヘルパー関数
# -----------------------------------------------------------------------------

def format_size(size_bytes: float) -> str:
    """バイト数を人間が読みやすい形式 (KB, MB) に変換"""
    if size_bytes <= 0:
        return "0 B"
    size_name = ("B", "KB", "MB", "GB")
    i = int(math.floor(math.log(size_bytes, 1024)))
    p = math.pow(1024, i)
    s = round(size_bytes / p, 2)
    return f"{s} {size_name[i]}"

def get_mesh_stl_bytes(mesh: trimesh.Trimesh) -> bytes:
    """TrimeshオブジェクトをバイナリSTLのバイトデータに変換"""
    return mesh.export(file_type='stl')

def estimate_stl_size_bytes(face_count: int) -> float:
    """バイナリSTLの予想ファイルサイズを計算 (ヘッダー80B + 面数4B + 各面50B)"""
    return 80 + 4 + (face_count * 50)

def render_threejs_viewer(
    mesh_orig: trimesh.Trimesh,
    label_orig: str = "元メッシュ",
    mesh_remesh: trimesh.Trimesh = None,
    label_remesh: str = "QEMリメッシュ後",
    height: int = 590
):
    """Three.js (WebGL) による50〜200/mm²最適化レンジ対応 2画面リアルタイム同期3D比較ビューアー"""
    orig_stl_bytes = get_mesh_stl_bytes(mesh_orig)
    orig_b64 = base64.b64encode(orig_stl_bytes).decode('ascii')
    
    is_dual = mesh_remesh is not None
    remesh_b64 = ""
    if is_dual:
        remesh_stl_bytes = get_mesh_stl_bytes(mesh_remesh)
        remesh_b64 = base64.b64encode(remesh_stl_bytes).decode('ascii')
    
    dual_js_flag = "true" if is_dual else "false"

    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            * {{
                box-sizing: border-box;
                margin: 0;
                padding: 0;
                user-select: none;
            }}
            body {{
                background-color: transparent;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                color: #F8FAFC;
                overflow: hidden;
            }}
            .viewer-card {{
                background: linear-gradient(135deg, rgba(15, 23, 42, 0.96), rgba(30, 41, 59, 0.92));
                border: 1px solid rgba(59, 130, 246, 0.35);
                border-radius: 12px;
                overflow: hidden;
                box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
            }}
            .toolbar {{
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                justify-content: space-between;
                padding: 8px 14px;
                background: rgba(15, 23, 42, 0.92);
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
                gap: 8px;
            }}
            .tool-group {{
                display: flex;
                align-items: center;
                gap: 5px;
            }}
            .tool-label {{
                font-size: 0.72rem;
                font-weight: 700;
                color: #94A3B8;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                margin-right: 2px;
            }}
            .btn {{
                background: rgba(51, 65, 85, 0.75);
                border: 1px solid rgba(148, 163, 184, 0.25);
                color: #E2E8F0;
                padding: 4px 9px;
                border-radius: 6px;
                font-size: 0.78rem;
                font-weight: 500;
                cursor: pointer;
                transition: all 0.15s ease;
                display: inline-flex;
                align-items: center;
                gap: 4px;
            }}
            .btn:hover {{
                background: rgba(71, 85, 105, 0.95);
                border-color: rgba(96, 165, 250, 0.5);
                color: #FFFFFF;
            }}
            .btn.active {{
                background: #2563EB;
                border-color: #60A5FA;
                color: #FFFFFF;
                box-shadow: 0 0 10px rgba(37, 99, 235, 0.4);
            }}
            .btn-scale.active {{
                background: #0284C7;
                border-color: #38BDF8;
                box-shadow: 0 0 10px rgba(56, 189, 248, 0.45);
            }}
            .btn-sync.active {{
                background: #059669;
                border-color: #34D399;
                box-shadow: 0 0 10px rgba(5, 150, 105, 0.4);
            }}
            .viewport-container {{
                display: grid;
                grid-template-columns: {"1fr 1fr" if is_dual else "1fr"};
                height: {height - 95}px;
                position: relative;
                background: radial-gradient(circle at center, #1E293B 0%, #0F172A 100%);
            }}
            .viewport-pane {{
                position: relative;
                width: 100%;
                height: 100%;
                overflow: hidden;
            }}
            {"#pane-left { border-right: 1px solid rgba(255, 255, 255, 0.12); }" if is_dual else ""}
            .pane-header {{
                position: absolute;
                top: 10px;
                left: 12px;
                right: 12px;
                z-index: 10;
                display: flex;
                justify-content: space-between;
                align-items: center;
                pointer-events: none;
            }}
            .pane-badge {{
                background: rgba(15, 23, 42, 0.88);
                backdrop-filter: blur(8px);
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 0.78rem;
                font-weight: 600;
                color: #F8FAFC;
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
            }}
            .badge-orig {{
                border-left: 3px solid #3B82F6;
            }}
            .badge-remesh {{
                border-left: 3px solid #10B981;
            }}
            .scale-bar-box {{
                position: absolute;
                bottom: 10px;
                right: 12px;
                background: rgba(15, 23, 42, 0.85);
                backdrop-filter: blur(6px);
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 6px;
                padding: 4px 10px;
                pointer-events: none;
                z-index: 10;
                display: flex;
                flex-direction: column;
                align-items: center;
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.4);
            }}
            .scale-bar-line {{
                height: 3px;
                background: #38BDF8;
                border-left: 2px solid #FFFFFF;
                border-right: 2px solid #FFFFFF;
                margin-bottom: 2px;
                transition: width 0.1s ease;
            }}
            .scale-bar-label {{
                font-size: 0.7rem;
                font-weight: 700;
                color: #E2E8F0;
                letter-spacing: 0.05em;
            }}
            canvas {{
                width: 100% !important;
                height: 100% !important;
                display: block;
                outline: none;
            }}
            .footer-tip {{
                padding: 5px 14px;
                background: rgba(15, 23, 42, 0.95);
                border-top: 1px solid rgba(255, 255, 255, 0.06);
                font-size: 0.75rem;
                color: #94A3B8;
                display: flex;
                justify-content: space-between;
                align-items: center;
            }}
            .loader-overlay {{
                position: absolute;
                inset: 0;
                background: rgba(15, 23, 42, 0.9);
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                z-index: 50;
                transition: opacity 0.25s ease;
            }}
            .spinner {{
                width: 32px;
                height: 32px;
                border: 3px solid rgba(59, 130, 246, 0.2);
                border-top-color: #3B82F6;
                border-radius: 50%;
                animation: spin 0.8s linear infinite;
                margin-bottom: 8px;
            }}
            @keyframes spin {{
                to {{ transform: rotate(360deg); }}
            }}
        </style>
        <!-- Three.js + OrbitControls + STLLoader (CDN) -->
        <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/loaders/STLLoader.js"></script>
    </head>
    <body>
        <div class="viewer-card">
            <div class="toolbar">
                <div class="tool-group">
                    <span class="tool-label">表示形式</span>
                    <button class="btn active" id="btn-mode-hybrid" onclick="setDisplayMode('hybrid')">🔷 メッシュ線＋面</button>
                    <button class="btn" id="btn-mode-surface" onclick="setDisplayMode('surface')">🧊 面のみ</button>
                    <button class="btn" id="btn-mode-wire" onclick="setDisplayMode('wire')">🕸️ 線のみ</button>
                </div>
                <div class="tool-group">
                    <span class="tool-label">視点倍率</span>
                    <button class="btn btn-scale active" id="btn-scale-detail" onclick="setViewScale('detail')">🔍 粗さ比較 (50〜200/mm²最適)</button>
                    <button class="btn btn-scale" id="btn-scale-mid" onclick="setViewScale('mid')">🔎 中域</button>
                    <button class="btn btn-scale" id="btn-scale-all" onclick="setViewScale('all')">🌐 全体</button>
                </div>
                <div class="tool-group">
                    {"<button class='btn btn-sync active' id='btn-sync' onclick='toggleSync()'>🔄 左右連動: ON</button>" if is_dual else ""}
                    <button class="btn" id="btn-flat" onclick="toggleFlatShading()">💡 陰影: ファセット</button>
                </div>
                <div class="tool-group">
                    <span class="tool-label">向き</span>
                    <button class="btn" onclick="setPresetView('iso')">斜視</button>
                    <button class="btn" onclick="setPresetView('front')">正面</button>
                    <button class="btn" onclick="setPresetView('top')">上面</button>
                </div>
            </div>
            
            <div class="viewport-container">
                <div id="loader" class="loader-overlay">
                    <div class="spinner"></div>
                    <div style="font-size: 0.85rem; color: #94A3B8;">WebGL GPU 展開中...</div>
                </div>
                
                <!-- 左ペイン: 元メッシュ -->
                <div class="viewport-pane" id="pane-left">
                    <div class="pane-header">
                        <div class="pane-badge badge-orig">{label_orig}</div>
                    </div>
                    <canvas id="canvas-left"></canvas>
                    <div class="scale-bar-box" id="scale-box-left">
                        <div class="scale-bar-line" id="scale-line-left" style="width: 60px;"></div>
                        <div class="scale-bar-label" id="scale-label-left">1 mm</div>
                    </div>
                </div>
                
                <!-- 右ペイン: リメッシュ後 (デュアル表示時のみ) -->
                {"<div class='viewport-pane' id='pane-right'><div class='pane-header'><div class='pane-badge badge-remesh'>" + label_remesh + "</div></div><canvas id='canvas-right'></canvas><div class='scale-bar-box' id='scale-box-right'><div class='scale-bar-line' id='scale-line-right' style='width: 60px;'></div><div class='scale-bar-label' id='scale-label-right'>1 mm</div></div></div>" if is_dual else ""}
            </div>
            
            <div class="footer-tip">
                <span>🖱️ <b>左ドラッグ</b>: 回転 ｜ <b>右ドラッグ</b>: 平行移動 ｜ <b>ホイール</b>: ズーム{" (左右リアルタイム連動)" if is_dual else ""}</span>
                <span style="color: #38BDF8;">📏 右下に実寸スケールバー表示中 (50〜200/mm² 最適レンジ表示)</span>
            </div>
        </div>

        <script>
            const isDual = {dual_js_flag};
            const origB64 = "{orig_b64}";
            const remeshB64 = "{remesh_b64}";

            function base64ToArrayBuffer(base64) {{
                const binary_string = window.atob(base64);
                const len = binary_string.length;
                const bytes = new Uint8Array(len);
                for (let i = 0; i < len; i++) {{
                    bytes[i] = binary_string.charCodeAt(i);
                }}
                return bytes.buffer;
            }}

            let sceneL, sceneR, cameraL, cameraR, rendererL, rendererR, controlsL, controlsR;
            let meshL, meshR, wireL, wireR;
            let matL, matR, wireMatL, wireMatR;
            let isSyncing = isDual;
            let isFlatShading = true;
            let activeDragSide = null;
            let currentScaleMode = 'detail';
            let currentAngle = 'iso';

            // モデル寸法関連
            let modelRadius = 30;
            let surfaceCenter = new THREE.Vector3(0, 0, 0);
            let detailDistance = 8.0;
            let midDistance = 30.0;
            let overviewDistance = 80.0;

            function init() {{
                const paneL = document.getElementById('pane-left');
                const canvasL = document.getElementById('canvas-left');
                const wL = paneL.clientWidth || 400;
                const hL = paneL.clientHeight || 450;

                // 1. Scene
                sceneL = new THREE.Scene();
                if (isDual) sceneR = new THREE.Scene();

                // 2. Camera (Nearを0.05にして極至近距離でもクリッピングしない)
                const aspect = wL / hL;
                cameraL = new THREE.PerspectiveCamera(45, aspect, 0.05, 5000);
                if (isDual) cameraR = new THREE.PerspectiveCamera(45, aspect, 0.05, 5000);

                // 3. Renderer
                rendererL = new THREE.WebGLRenderer({{ canvas: canvasL, antialias: true, alpha: true, powerPreference: "high-performance" }});
                rendererL.setSize(wL, hL);
                rendererL.setPixelRatio(Math.min(window.devicePixelRatio, 2));

                if (isDual) {{
                    const paneR = document.getElementById('pane-right');
                    const canvasR = document.getElementById('canvas-right');
                    rendererR = new THREE.WebGLRenderer({{ canvas: canvasR, antialias: true, alpha: true, powerPreference: "high-performance" }});
                    rendererR.setSize(paneR.clientWidth || 400, paneR.clientHeight || 450);
                    rendererR.setPixelRatio(Math.min(window.devicePixelRatio, 2));
                }}

                // 4. Lights
                function addLights(scene) {{
                    const ambient = new THREE.AmbientLight(0xffffff, 0.65);
                    scene.add(ambient);
                    
                    const dir1 = new THREE.DirectionalLight(0xffffff, 0.85);
                    dir1.position.set(1.5, 2, 2).normalize();
                    scene.add(dir1);
                    
                    const dir2 = new THREE.DirectionalLight(0x90cdf4, 0.35);
                    dir2.position.set(-1.5, -1, -1).normalize();
                    scene.add(dir2);
                }}
                addLights(sceneL);
                if (isDual) addLights(sceneR);

                // 5. Orbit Controls
                controlsL = new THREE.OrbitControls(cameraL, canvasL);
                controlsL.enableDamping = true;
                controlsL.dampingFactor = 0.08;

                if (isDual) {{
                    const canvasR = document.getElementById('canvas-right');
                    controlsR = new THREE.OrbitControls(cameraR, canvasR);
                    controlsR.enableDamping = true;
                    controlsR.dampingFactor = 0.08;

                    canvasL.addEventListener('pointerdown', () => {{ activeDragSide = 'L'; }});
                    canvasR.addEventListener('pointerdown', () => {{ activeDragSide = 'R'; }});
                    window.addEventListener('pointerup', () => {{ activeDragSide = null; }});
                }}

                // 6. STL Load & Geometry
                const loader = new THREE.STLLoader();
                const geomL = loader.parse(base64ToArrayBuffer(origB64));
                geomL.computeVertexNormals();
                geomL.center();
                geomL.computeBoundingBox();
                geomL.computeBoundingSphere();

                const box = geomL.boundingBox;
                modelRadius = geomL.boundingSphere.radius || 30;
                
                // 50〜200 facets/mm² の三角形 (一辺 0.1〜0.2mm) が
                // 画面上で 1つあたり 12〜25px で最も鮮明に比較できる視野を計算:
                // 画面垂直高さに実寸 約 5〜8mm が入る距離 D ≈ 6〜10mm
                detailDistance = Math.max(3.5, Math.min(12.0, modelRadius * 0.35));
                midDistance = Math.max(12.0, modelRadius * 0.9);
                overviewDistance = modelRadius * 2.3;

                // 表面上の注目点 (前面側の表面)
                surfaceCenter = new THREE.Vector3(0, 0, box.max.z * 0.8);

                // Materials
                matL = new THREE.MeshStandardMaterial({{
                    color: 0x3B82F6,
                    roughness: 0.4,
                    metalness: 0.12,
                    flatShading: true,
                    polygonOffset: true,
                    polygonOffsetFactor: 1,
                    polygonOffsetUnits: 1
                }});
                meshL = new THREE.Mesh(geomL, matL);
                sceneL.add(meshL);

                // Wireframe L
                const wireGeomL = new THREE.WireframeGeometry(geomL);
                wireMatL = new THREE.LineBasicMaterial({{ color: 0xFFFFFF, transparent: true, opacity: 0.32 }});
                wireL = new THREE.LineSegments(wireGeomL, wireMatL);
                meshL.add(wireL);

                // Dual Remeshed Setup
                if (isDual) {{
                    const geomR = loader.parse(base64ToArrayBuffer(remeshB64));
                    geomR.computeVertexNormals();
                    geomR.center();

                    matR = new THREE.MeshStandardMaterial({{
                        color: 0x10B981,
                        roughness: 0.4,
                        metalness: 0.12,
                        flatShading: true,
                        polygonOffset: true,
                        polygonOffsetFactor: 1,
                        polygonOffsetUnits: 1
                    }});
                    meshR = new THREE.Mesh(geomR, matR);
                    sceneR.add(meshR);

                    const wireGeomR = new THREE.WireframeGeometry(geomR);
                    wireMatR = new THREE.LineBasicMaterial({{ color: 0xFFFFFF, transparent: true, opacity: 0.38 }});
                    wireR = new THREE.LineSegments(wireGeomR, wireMatR);
                    meshR.add(wireR);
                }}

                // 【標準表示】50〜200 facets/mm² の粗さ比較に最適化されたクローズアップ視点をセット！
                setViewScale('detail');

                // ローダー非表示
                const loaderEl = document.getElementById('loader');
                if (loaderEl) {{
                    loaderEl.style.opacity = '0';
                    setTimeout(() => {{ loaderEl.style.display = 'none'; }}, 250);
                }}

                window.addEventListener('resize', onWindowResize);
                animate();
            }}

            function applyCameraPositions(pos, target) {{
                cameraL.position.copy(pos);
                cameraL.lookAt(target);
                controlsL.target.copy(target);
                controlsL.update();

                if (isDual && cameraR) {{
                    cameraR.position.copy(pos);
                    cameraR.lookAt(target);
                    controlsR.target.copy(target);
                    controlsR.update();
                }}
                updateScaleBar();
            }}

            function setViewScale(mode) {{
                currentScaleMode = mode;
                document.querySelectorAll('.btn-scale').forEach(b => b.classList.remove('active'));

                let dist = detailDistance;
                let target = surfaceCenter.clone();

                if (mode === 'detail') {{
                    // 50〜200/mm² 粗さ比較最適レンジ (標準)
                    const btn = document.getElementById('btn-scale-detail');
                    if (btn) btn.classList.add('active');
                    dist = detailDistance;
                    target = surfaceCenter.clone();
                }} else if (mode === 'mid') {{
                    const btn = document.getElementById('btn-scale-mid');
                    if (btn) btn.classList.add('active');
                    dist = midDistance;
                    target = new THREE.Vector3(0, 0, 0);
                }} else if (mode === 'all') {{
                    const btn = document.getElementById('btn-scale-all');
                    if (btn) btn.classList.add('active');
                    dist = overviewDistance;
                    target = new THREE.Vector3(0, 0, 0);
                }}

                let pos = new THREE.Vector3();
                if (currentAngle === 'iso') {{
                    pos.set(target.x + dist * 0.65, target.y + dist * 0.55, target.z + dist * 0.75);
                }} else if (currentAngle === 'front') {{
                    pos.set(target.x, target.y, target.z + dist * 1.1);
                }} else if (currentAngle === 'top') {{
                    pos.set(target.x, target.y + dist * 1.1, target.z + 0.001);
                }}
                applyCameraPositions(pos, target);
            }}

            function setPresetView(angle) {{
                currentAngle = angle;
                setViewScale(currentScaleMode);
            }}

            function syncFromL() {{
                if (!isDual || !cameraR) return;
                cameraR.position.copy(cameraL.position);
                cameraR.quaternion.copy(cameraL.quaternion);
                cameraR.zoom = cameraL.zoom;
                cameraR.updateProjectionMatrix();
                controlsR.target.copy(controlsL.target);
            }}

            function syncFromR() {{
                if (!isDual || !cameraL) return;
                cameraL.position.copy(cameraR.position);
                cameraL.quaternion.copy(cameraR.quaternion);
                cameraL.zoom = cameraR.zoom;
                cameraL.updateProjectionMatrix();
                controlsL.target.copy(controlsR.target);
            }}

            function updateScaleBar() {{
                if (!cameraL || !controlsL || !rendererL) return;
                
                // カメラからターゲットへの距離
                const dist = cameraL.position.distanceTo(controlsL.target);
                const h = rendererL.domElement.clientHeight || 450;
                const fovRad = (cameraL.fov * Math.PI) / 180;
                
                // 画面全体の垂直実寸高さ (mm)
                const visibleHeightMm = 2 * dist * Math.tan(fovRad / 2);
                if (visibleHeightMm <= 0) return;
                
                // 1mmあたりのピクセル数
                const pxPerMm = h / visibleHeightMm;
                
                // 適切なスケール値の決定 (0.5mm, 1mm, 2mm, 5mm, 10mm, 20mm)
                let scaleValMm = 1;
                if (pxPerMm > 120) scaleValMm = 0.5;
                else if (pxPerMm > 35) scaleValMm = 1;
                else if (pxPerMm > 18) scaleValMm = 2;
                else if (pxPerMm > 8) scaleValMm = 5;
                else if (pxPerMm > 3) scaleValMm = 10;
                else scaleValMm = 20;

                const barWidthPx = Math.max(12, Math.min(180, pxPerMm * scaleValMm));
                
                const lineL = document.getElementById('scale-line-left');
                const labelL = document.getElementById('scale-label-left');
                if (lineL && labelL) {{
                    lineL.style.width = barWidthPx.toFixed(1) + 'px';
                    labelL.textContent = scaleValMm + ' mm';
                }}

                if (isDual) {{
                    const lineR = document.getElementById('scale-line-right');
                    const labelR = document.getElementById('scale-label-right');
                    if (lineR && labelR) {{
                        lineR.style.width = barWidthPx.toFixed(1) + 'px';
                        labelR.textContent = scaleValMm + ' mm';
                    }}
                }}
            }}

            function setDisplayMode(mode) {{
                document.getElementById('btn-mode-hybrid').classList.remove('active');
                document.getElementById('btn-mode-surface').classList.remove('active');
                document.getElementById('btn-mode-wire').classList.remove('active');

                if (mode === 'hybrid') {{
                    document.getElementById('btn-mode-hybrid').classList.add('active');
                    matL.visible = true; wireMatL.visible = true; wireMatL.opacity = 0.32;
                    if (isDual) {{ matR.visible = true; wireMatR.visible = true; wireMatR.opacity = 0.38; }}
                }} else if (mode === 'surface') {{
                    document.getElementById('btn-mode-surface').classList.add('active');
                    matL.visible = true; wireMatL.visible = false;
                    if (isDual) {{ matR.visible = true; wireMatR.visible = false; }}
                }} else if (mode === 'wire') {{
                    document.getElementById('btn-mode-wire').classList.add('active');
                    matL.visible = false; wireMatL.visible = true; wireMatL.opacity = 0.88;
                    if (isDual) {{ matR.visible = false; wireMatR.visible = true; wireMatR.opacity = 0.88; }}
                }}
            }}

            function toggleSync() {{
                if (!isDual) return;
                isSyncing = !isSyncing;
                const btn = document.getElementById('btn-sync');
                if (isSyncing) {{
                    btn.classList.add('active');
                    btn.innerHTML = '🔄 左右連動: ON';
                    syncFromL();
                }} else {{
                    btn.classList.remove('active');
                    btn.innerHTML = '🔓 個別操作: OFF';
                }}
            }}

            function toggleFlatShading() {{
                isFlatShading = !isFlatShading;
                matL.flatShading = isFlatShading;
                matL.needsUpdate = true;
                if (isDual) {{
                    matR.flatShading = isFlatShading;
                    matR.needsUpdate = true;
                }}
                const btn = document.getElementById('btn-flat');
                btn.innerHTML = isFlatShading ? '💡 陰影: ファセット' : '✨ 陰影: スムース';
            }}

            function onWindowResize() {{
                const paneL = document.getElementById('pane-left');
                if (!paneL) return;
                const wL = paneL.clientWidth;
                const hL = paneL.clientHeight;
                
                cameraL.aspect = wL / hL;
                cameraL.updateProjectionMatrix();
                rendererL.setSize(wL, hL);

                if (isDual) {{
                    const paneR = document.getElementById('pane-right');
                    cameraR.aspect = paneR.clientWidth / paneR.clientHeight;
                    cameraR.updateProjectionMatrix();
                    rendererR.setSize(paneR.clientWidth, paneR.clientHeight);
                }}
                updateScaleBar();
            }}

            function animate() {{
                requestAnimationFrame(animate);

                controlsL.update();
                if (isDual) {{
                    controlsR.update();
                    if (isSyncing) {{
                        if (activeDragSide === 'L') {{
                            syncFromL();
                        }} else if (activeDragSide === 'R') {{
                            syncFromR();
                        }}
                    }}
                }}

                updateScaleBar();

                rendererL.render(sceneL, cameraL);
                if (isDual) rendererR.render(sceneR, cameraR);
            }}

            window.onload = () => {{
                if (typeof THREE !== 'undefined' && typeof THREE.STLLoader !== 'undefined') {{
                    init();
                }} else {{
                    let retries = 0;
                    const timer = setInterval(() => {{
                        retries++;
                        if (typeof THREE !== 'undefined' && typeof THREE.STLLoader !== 'undefined') {{
                            clearInterval(timer);
                            init();
                        }} else if (retries > 30) {{
                            clearInterval(timer);
                            document.getElementById('loader').innerHTML = '<div style="color:#F87171;padding:20px;text-align:center;">Three.js の読み込みに失敗しました。</div>';
                        }}
                    }}, 100);
                }}
            }};
        </script>
    </body>
    </html>
    """
    components.html(html_code, height=height)

def generate_sample_stl(mesh_type: str = "high_res_sphere") -> tuple[trimesh.Trimesh, str]:
    """動作確認用のサンプル高密度STLメッシュを作成"""
    if mesh_type == "high_res_sphere":
        # 非常に細かな球体 (サブディビジョン高)
        mesh = trimesh.creation.icosphere(subdivisions=5, radius=25.0)
        filename = "sample_icosphere_high_res.stl"
    elif mesh_type == "torus":
        # トーラス
        mesh = trimesh.creation.torus(major_radius=30.0, minor_radius=10.0, section_segments=64, ring_segments=128)
        filename = "sample_torus_high_res.stl"
    else:
        mesh = trimesh.creation.icosphere(subdivisions=4, radius=20.0)
        filename = "sample_mesh.stl"
    return mesh, filename

def render_qem_explanation():
    """QEM (Quadric Error Metrics) アルゴリズムの技術解説と参考サイトリンクを表示"""
    with st.expander("📖 QEM (Quadric Error Metrics: 二次誤差指標) アルゴリズムの詳細解説 & 参考リンク", expanded=False):
        st.markdown("""
        #### 💡 QEM アルゴリズムとは？
        **QEM（Quadric Error Metrics：二次誤差指標）** は、1997年にカーネギーメロン大学の Michael Garland 氏と Paul S. Heckbert 氏によって発表された、3Dメッシュ削減（デシメーション）のデファクトスタンダード手法です。
        
        Blender、MeshLab、Unreal Engine、CADソフトウェアなどのメッシュ簡略化（LOD生成）機能の基盤としても世界中で広く採用されています。
        
        ---
        
        #### ⚙️ なぜ「形状を崩さずに」高速軽量化できるのか？
        1. **辺の縮約 (Edge Collapse)**:
           メッシュの辺（エッジ）の両端にある2頂点を1点に統合することで、その辺を共有していた三角ポリゴンを自然に削減します。
        2. **二次誤差（Quadric Error）による幾何学的評価**:
           「どの辺をどの位置に縮約すれば、元の形状からのズレ（幾何誤差）が最も小さいか」を評価します。
           各頂点から隣接面への**距離の2乗和**を対称行列（$Q$ 行列）として保持し、行列の単純な加算だけで統合後の誤差と最適頂点座標を一瞬で算出できます。
        3. **特徴稜線・角の自動保護**:
           平坦な部分や緩やかな曲面は誤差が小さいため大胆に削減され、逆に急激に角度が変わるエッジやコーナー（角）は「誤差が大きい」と判定されて優先的に残されます。
        
        ---
        
        #### 🔗 詳細を知りたい方のための解説サイト & 論文リンク
        """)
        
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("""
            **📄 原著論文 (SIGGRAPH 1997)**  
            [Surface Simplification Using Quadric Error Metrics](https://www.cs.cmu.edu/~./garland/quadrics/quadrics.html)  
            カーネギーメロン大学の公式ページ。論文PDF（[PDF直リンク](https://www.cs.cmu.edu/~./garland/Papers/quadrics.pdf)）や初期のQSlim実装が公開されています。
            """)
        with c2:
            st.markdown("""
            **🌐 Wikipedia (技術概要・数式)**  
            [Quadric error metric - Wikipedia](https://en.wikipedia.org/wiki/Quadric_error_metric)  
            二次形式による誤差計算式や、優先度付きキュー（Priority Queue）を用いた greedy アルゴリズムの手順が体系的にまとめられています。
            """)
        with c3:
            st.markdown("""
            **💻 使用ライブラリ (GitHub)**  
            [pyvista / fast-simplification](https://github.com/pyvista/fast-simplification)  
            本アプリ内部で C++ 高速実装を Python から呼び出しているオープンソースライブラリです。数万〜数十万面のメッシュを数秒で処理します。
            """)

# -----------------------------------------------------------------------------
# セッション状態の初期化
# -----------------------------------------------------------------------------
if 'orig_mesh' not in st.session_state:
    st.session_state.orig_mesh = None
if 'orig_filename' not in st.session_state:
    st.session_state.orig_filename = ""
if 'orig_filepath' not in st.session_state:
    st.session_state.orig_filepath = ""
if 'orig_bytes' not in st.session_state:
    st.session_state.orig_bytes = None
if 'remeshed_mesh' not in st.session_state:
    st.session_state.remeshed_mesh = None
if 'remeshed_bytes' not in st.session_state:
    st.session_state.remeshed_bytes = None
if 'process_time' not in st.session_state:
    st.session_state.process_time = 0.0

# -----------------------------------------------------------------------------
# メイン画面ヘッダー
# -----------------------------------------------------------------------------
st.markdown("""
<div style="display: flex; align-items: center; gap: 12px; margin-bottom: 1rem;">
    <span style="font-size: 2.2rem;">🧊</span>
    <div>
        <h1 style="margin: 0; padding: 0; font-size: 2rem; font-weight: 800; background: linear-gradient(90deg, #60A5FA, #A78BFA); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
            STL メッシュ削減 & QEMリメッシュアプリ
        </h1>
        <p style="margin: 0; color: #94A3B8; font-size: 0.95rem;">
            Quadric Error Metrics (QEM) アルゴリズムにより、3Dモデルの形状特徴を厳格に維持しながら軽量化を行います。
        </p>
    </div>
</div>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# サイドバー: 設定 & ファイル入力
# -----------------------------------------------------------------------------
with st.sidebar:
    st.header("📥 1. STLデータのインポート")
    
    input_method = st.radio(
        "インポート方法の選択",
        ["ファイルアップロード", "ローカルパス指定", "サンプルデータ生成"],
        index=0
    )
    
    loaded_mesh = None
    file_name = ""
    file_path = ""
    raw_bytes = None
    
    if input_method == "ファイルアップロード":
        uploaded_file = st.file_uploader("STLファイルを選択またはドロップ", type=["stl"])
        if uploaded_file is not None:
            file_name = uploaded_file.name
            raw_bytes = uploaded_file.getvalue()
            file_obj = io.BytesIO(raw_bytes)
            try:
                loaded_mesh = trimesh.load(file_obj, file_type='stl')
            except Exception as e:
                st.error(f"ファイル読み込みエラー: {e}")
                
    elif input_method == "ローカルパス指定":
        file_path_input = st.text_input(
            "ローカルのSTLファイル絶対パス",
            placeholder=r"C:\models\sample.stl"
        )
        if file_path_input and os.path.exists(file_path_input):
            file_path = file_path_input
            file_name = os.path.basename(file_path_input)
            try:
                with open(file_path_input, 'rb') as f:
                    raw_bytes = f.read()
                loaded_mesh = trimesh.load(file_path_input)
            except Exception as e:
                st.error(f"パス指定読み込みエラー: {e}")
        elif file_path_input:
            st.warning("指定されたパスが存在しません。")
            
    else:  # サンプルデータ生成
        sample_type = st.selectbox("サンプルモデル選択", ["高密度ICOSPHERE球", "高密度トーラス"])
        if st.button("サンプルメッシュ生成", use_container_width=True):
            st_type = "high_res_sphere" if "球" in sample_type else "torus"
            loaded_mesh, file_name = generate_sample_stl(st_type)
            raw_bytes = get_mesh_stl_bytes(loaded_mesh)
            st.success(f"サンプルメッシュ「{file_name}」を生成しました。")

    # 新しいメッシュが読み込まれた場合のセッション更新
    if loaded_mesh is not None:
        if st.session_state.orig_filename != file_name or st.session_state.orig_bytes != raw_bytes:
            st.session_state.orig_mesh = loaded_mesh
            st.session_state.orig_filename = file_name
            st.session_state.orig_filepath = file_path
            st.session_state.orig_bytes = raw_bytes
            st.session_state.remeshed_mesh = None
            st.session_state.remeshed_bytes = None

    st.markdown("---")
    st.header("⚡ 3D表示エンジン")
    st.markdown("""
    <div style="background: rgba(16, 185, 129, 0.1); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 8px; padding: 10px; font-size: 0.85rem;">
        <b style="color: #34D399;">WebGL GPU 加速有効</b><br>
        <span style="color: #94A3B8;">Three.js によるバイナリ直接描画。比較画面で左右の回転・ズームが完全リアルタイム連動します。</span>
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("---")
    st.header("📚 QEM アルゴリズム詳細")
    st.markdown("""
    <div style="font-size: 0.82rem; color: #94A3B8; line-height: 1.5; margin-bottom: 0.8rem;">
        <b>Quadric Error Metrics (二次誤差指標)</b><br>
        カーネギーメロン大学の M. Garland らによって提唱された、物体の輪郭・シャープなエッジを厳格に保持しながら高速にポリゴンを削減する業界標準アルゴリズムです。
    </div>
    """, unsafe_allow_html=True)
    
    st.link_button("📄 原著論文 (CMU 公式)", "https://www.cs.cmu.edu/~./garland/quadrics/quadrics.html", use_container_width=True)
    st.link_button("🌐 Wikipedia: QEM 解説 (英語)", "https://en.wikipedia.org/wiki/Quadric_error_metric", use_container_width=True)
    st.link_button("💻 fast-simplification (GitHub)", "https://github.com/pyvista/fast-simplification", use_container_width=True)
    
    st.markdown("---")
    st.markdown("""
    <div style="font-size: 0.78rem; color: #64748B;">
        💡 <b>運用コスト</b>: 0円 (完全ローカル処理)<br>
        ⚙️ <b>コアエンジン</b>: Garland-Heckbert QEM
    </div>
    """, unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# メインコンテンツエリア
# -----------------------------------------------------------------------------

orig_mesh = st.session_state.orig_mesh

if orig_mesh is None:
    # 未読み込み状態の案内
    st.info("👈 サイドバーからSTLファイルをアップロード、またはローカルパスを指定してください。")
    
    # 使い方ガイド
    st.markdown("""
    ### 🔰 使い方
    1. **サイドバー**からSTLファイルを選択（またはサンプルメッシュを生成）します。
    2. インポートされたモデルの **表面積**、**三角ポリゴン数**、**メッシュ密度 ($1\\text{mm}^2$あたりの面数)** を確認します。
    3. **目標メッシュ密度スライダー**を動かして、削減後の想定ファイル容量と軽量化率を確認します。
    4. **「⚡ リメッシュ実行 (QEM)」** ボタンを押すと、形状を崩さずにメッシュを縮減します。
    5. 元のフォルダまたは指定フォルダに**保存**、あるいはブラウザから**ダウンロード**します。
    """)
    
    # QEMアルゴリズムの解説 & リンク
    render_qem_explanation()
else:
    # 元データの解析パラメータ
    orig_faces = len(orig_mesh.faces)
    orig_vertices = len(orig_mesh.vertices)
    orig_area = float(orig_mesh.area)  # mm^2
    orig_file_size = len(st.session_state.orig_bytes) if st.session_state.orig_bytes else estimate_stl_size_bytes(orig_faces)
    
    # メッシュ密度 (面数 / 表面積 mm^2)
    orig_density = orig_faces / orig_area if orig_area > 0 else 0.0
    
    # バウンディングボックス寸法
    extents = orig_mesh.extents
    
    # -------------------------------------------------------------------------
    # インポートデータ基本情報表示
    # -------------------------------------------------------------------------
    st.subheader(f"📄 インポートデータ: `{st.session_state.orig_filename}`")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-title">表面積 (Area)</div>
            <div class="stat-value">{orig_area:,.2f} <span style="font-size: 1rem;">mm²</span></div>
            <div class="stat-sub">外形: {extents[0]:.1f} × {extents[1]:.1f} × {extents[2]:.1f} mm</div>
        </div>
        """, unsafe_allow_html=True)
        
    with col2:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-title">三角メッシュ数 (Facets)</div>
            <div class="stat-value">{orig_faces:,}</div>
            <div class="stat-sub">頂点数: {orig_vertices:,} pt</div>
        </div>
        """, unsafe_allow_html=True)
        
    with col3:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-title">現在のメッシュ密度</div>
            <div class="stat-highlight">{orig_density:.4f}</div>
            <div class="stat-sub">facets / mm²</div>
        </div>
        """, unsafe_allow_html=True)

    with col4:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-title">元ファイル容量</div>
            <div class="stat-value">{format_size(orig_file_size)}</div>
            <div class="stat-sub">バイナリSTL形式</div>
        </div>
        """, unsafe_allow_html=True)

    with st.expander("🔍 インポートした元メッシュの3Dプレビューを確認する", expanded=False):
        render_threejs_viewer(
            mesh_orig=orig_mesh,
            label_orig=f"{st.session_state.orig_filename} ({orig_faces:,} 面 | {orig_density:.3f} f/mm²)",
            mesh_remesh=None,
            height=460
        )

    st.markdown("---")

    # -------------------------------------------------------------------------
    # メッシュ密度設定 & 容量シミュレーション
    # -------------------------------------------------------------------------
    st.subheader("🎛️ 2. リメッシュ設定 & 削減率シミュレーション")
    
    sim_col1, sim_col2 = st.columns([3, 2])
    
    with sim_col1:
        st.markdown("##### 1 mm² あたりの目標メッシュ密度を指定")
        
        # スライダー設定 (最小値: 0.0001 または 元密度の1%, 最大値: 元密度)
        min_density = max(0.0001, orig_density * 0.005)
        max_density = orig_density
        
        # 50〜200/mm² のクイック選択用セッションステート
        if "custom_density_val" not in st.session_state:
            st.session_state.custom_density_val = None

        st.markdown("<div style='font-size: 0.8rem; color: #94A3B8; margin-bottom: 4px;'>🎯 推奨レンジ (50〜200 facets/mm²):</div>", unsafe_allow_html=True)
        q_cols = st.columns(4)
        for idx, q_val in enumerate([50.0, 100.0, 150.0, 200.0]):
            with q_cols[idx]:
                if orig_density >= q_val:
                    if st.button(f"{int(q_val)}/mm²", key=f"q_btn_{int(q_val)}", use_container_width=True):
                        st.session_state.custom_density_val = float(q_val)
                        st.rerun()

        # デフォルト値の決定
        if st.session_state.custom_density_val is not None and min_density <= st.session_state.custom_density_val <= max_density:
            default_density = st.session_state.custom_density_val
        elif orig_density >= 100.0:
            default_density = 100.0
        elif orig_density >= 50.0:
            default_density = 50.0
        else:
            default_density = orig_density * 0.3
        
        target_density = st.slider(
            "目標メッシュ密度 (facets / mm²)",
            min_value=float(min_density),
            max_value=float(max_density),
            value=float(default_density),
            step=float((max_density - min_density) / 200),
            format="%.4f",
            help="※3D比較ビューアーは50〜200 facets/mm²のポリゴン粗さの違いが最も分かりやすい実寸レンジで標準表示されます。"
        )
        
        # 目標面数・削減割合の即時シミュレーション計算
        estimated_target_faces = max(4, int(round(target_density * orig_area)))
        # 元面数を超えないようガード
        estimated_target_faces = min(orig_faces, estimated_target_faces)
        
        reduction_pct = (1.0 - (estimated_target_faces / orig_faces)) * 100.0
        estimated_size = estimate_stl_size_bytes(estimated_target_faces)
        size_saved = orig_file_size - estimated_size

    with sim_col2:
        st.markdown("""
        <div class="stat-card" style="border-color: rgba(74, 222, 128, 0.4); background: linear-gradient(135deg, rgba(20, 83, 45, 0.3), rgba(15, 23, 42, 0.8));">
            <div class="stat-title">📉 軽量化予測 (シミュレーション)</div>
            <div style="display: flex; justify-content: space-between; align-items: baseline; margin-top: 0.5rem;">
                <div>
                    <span style="font-size: 0.9rem; color: #94A3B8;">予想面数:</span>
                    <strong style="color: #F8FAFC; font-size: 1.2rem;"> """ + f"{estimated_target_faces:,}" + """ 面</strong>
                </div>
                <div>
                    <span class="stat-reduction"> -""" + f"{reduction_pct:.1f}" + """ % 削減</span>
                </div>
            </div>
            <div style="margin-top: 0.8rem; padding-top: 0.8rem; border-top: 1px dashed rgba(255,255,255,0.1);">
                <div style="font-size: 0.85rem; color: #94A3B8;">予想ファイル容量</div>
                <div style="font-size: 1.5rem; font-weight: 700; color: #4ADE80;">
                    """ + f"{format_size(estimated_size)}" + """
                    <span style="font-size: 0.9rem; color: #94A3B8; font-weight: normal;">(元: """ + f"{format_size(orig_file_size)}" + """)</span>
                </div>
                <div style="font-size: 0.8rem; color: #38BDF8; margin-top: 0.2rem;">
                    💾 約 """ + f"{format_size(size_saved)}" + """ のディスク容量を節約
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # リメッシュ実行ボタン
    st.markdown("<br>", unsafe_allow_html=True)
    btn_col1, btn_col2, btn_col3 = st.columns([1, 2, 1])
    with btn_col2:
        execute_click = st.button("⚡ QEMリメッシュ実行 (形状保持削減)", type="primary", use_container_width=True)

    # QEMアルゴリズムの解説 & リンク
    render_qem_explanation()

    # -------------------------------------------------------------------------
    # QEMリメッシュ処理の実行
    # -------------------------------------------------------------------------
    if execute_click:
        with st.spinner("Garland-Heckbert QEMアルゴリズムでメッシュを削減中..."):
            t_start = time.time()
            try:
                # Trimesh の QEM 簡略化関数を呼び出し (fast-simplification)
                remeshed = orig_mesh.simplify_quadric_decimation(face_count=estimated_target_faces)
                t_end = time.time()
                
                # 処理結果のセッション保存
                st.session_state.remeshed_mesh = remeshed
                st.session_state.remeshed_bytes = get_mesh_stl_bytes(remeshed)
                st.session_state.process_time = t_end - t_start
                st.success(f"✨ リメッシュが完了しました！ (処理時間: {st.session_state.process_time:.2f}秒)")
            except ModuleNotFoundError as mne:
                st.error("`fast-simplification` ライブラリが見つかりません。ターミナルで `pip install fast-simplification` を実行してください。")
            except Exception as e:
                st.error(f"QEMリメッシュ実行時にエラーが発生しました: {e}")

    # -------------------------------------------------------------------------
    # 3. 実行結果表示 & 3D比較
    # -------------------------------------------------------------------------
    remeshed_mesh = st.session_state.remeshed_mesh
    
    if remeshed_mesh is not None:
        rem_faces = len(remeshed_mesh.faces)
        rem_vertices = len(remeshed_mesh.vertices)
        rem_area = float(remeshed_mesh.area)
        rem_bytes = st.session_state.remeshed_bytes
        rem_size = len(rem_bytes) if rem_bytes else estimate_stl_size_bytes(rem_faces)
        rem_density = rem_faces / rem_area if rem_area > 0 else 0.0
        
        actual_reduction = (1.0 - (rem_faces / orig_faces)) * 100.0
        actual_size_saved = orig_file_size - rem_size
        
        st.markdown("---")
        st.subheader("📊 3. リメッシュ処理結果 & 3D比較")
        
        res1, res2, res3, res4 = st.columns(4)
        with res1:
            st.markdown(f"""
            <div class="stat-card" style="border-color: rgba(59, 130, 246, 0.4);">
                <div class="stat-title">リメッシュ後 面数</div>
                <div class="stat-value">{rem_faces:,}</div>
                <div class="stat-sub">削減率: <span class="stat-reduction">-{actual_reduction:.1f}%</span></div>
            </div>
            """, unsafe_allow_html=True)
            
        with res2:
            st.markdown(f"""
            <div class="stat-card" style="border-color: rgba(59, 130, 246, 0.4);">
                <div class="stat-title">リメッシュ後 密度</div>
                <div class="stat-highlight">{rem_density:.4f}</div>
                <div class="stat-sub">facets / mm²</div>
            </div>
            """, unsafe_allow_html=True)
            
        with res3:
            st.markdown(f"""
            <div class="stat-card" style="border-color: rgba(59, 130, 246, 0.4);">
                <div class="stat-title">変更後ファイル容量</div>
                <div class="stat-value">{format_size(rem_size)}</div>
                <div class="stat-sub">実測節約: {format_size(actual_size_saved)}</div>
            </div>
            """, unsafe_allow_html=True)
            
        with res4:
            st.markdown(f"""
            <div class="stat-card" style="border-color: rgba(59, 130, 246, 0.4);">
                <div class="stat-title">表面積の変化</div>
                <div class="stat-value">{rem_area:,.2f} <span style="font-size: 1rem;">mm²</span></div>
                <div class="stat-sub">差分: {((rem_area - orig_area) / orig_area * 100):.2f}%</div>
            </div>
            """, unsafe_allow_html=True)

        # ---------------------------------------------------------------------
        # 3D ビューアー描画 (Three.js リアルタイム連動比較)
        # ---------------------------------------------------------------------
        label_orig = f"元メッシュ: {orig_faces:,} 面 | {orig_density:.3f} f/mm²"
        label_remesh = f"QEM後: {rem_faces:,} 面 | {rem_density:.3f} f/mm² (-{actual_reduction:.1f}%)"
        
        render_threejs_viewer(
            mesh_orig=orig_mesh,
            label_orig=label_orig,
            mesh_remesh=remeshed_mesh,
            label_remesh=label_remesh,
            height=580
        )

        # -------------------------------------------------------------------------
        # 4. 保存 & ダウンロード機能
        # -------------------------------------------------------------------------
        st.markdown("---")
        st.subheader("💾 4. リメッシュデータの保存")
        
        save_col1, save_col2 = st.columns(2)
        
        # デフォルト保存ファイル名の生成
        base_name, ext = os.path.splitext(st.session_state.orig_filename)
        if not base_name:
            base_name = "mesh"
        default_output_filename = f"{base_name}_remeshed_QEM{ext if ext else '.stl'}"

        with save_col1:
            st.markdown("##### 📁 ローカルPCのフォルダに保存")
            
            # 元フォルダパスの決定
            default_dir = ""
            if st.session_state.orig_filepath:
                default_dir = os.path.dirname(st.session_state.orig_filepath)
            
            save_folder = st.text_input(
                "保存先フォルダパス (元データと同じフォルダ、または希望のパス)",
                value=default_dir,
                placeholder=r"C:\models\output"
            )
            
            output_filename = st.text_input("保存ファイル名", value=default_output_filename)
            
            if st.button("ローカルディスクに保存実行", use_container_width=True):
                if not save_folder or not os.path.exists(save_folder):
                    st.error("有効な保存先フォルダパスを指定してください。")
                else:
                    full_save_path = os.path.join(save_folder, output_filename)
                    try:
                        remeshed_mesh.export(full_save_path, file_type='stl')
                        st.success(f"✅ ファイルを保存しました:\n`{full_save_path}`")
                    except Exception as e:
                        st.error(f"ファイル保存エラー: {e}")

        with save_col2:
            st.markdown("##### 🌐 ブラウザ経由でダウンロード")
            st.markdown("クラウドまたはブラウザ上で直接ファイルを取得したい場合に利用します。")
            st.markdown("<br>", unsafe_allow_html=True)
            
            # バイトデータがキャッシュされていない場合は生成
            download_data = rem_bytes if rem_bytes else get_mesh_stl_bytes(remeshed_mesh)

            st.download_button(
                label=f"⬇️ {default_output_filename} をダウンロード",
                data=download_data,
                file_name=default_output_filename,
                mime="application/sla",
                use_container_width=True
            )
