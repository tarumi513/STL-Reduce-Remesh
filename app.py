import os
import io
import time
import math
import numpy as np
import streamlit as st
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

def create_3d_mesh_fig(
    mesh: trimesh.Trimesh, 
    title: str, 
    color: str = "#3B82F6", 
    show_wireframe: bool = False,
    zoom_scale: float = 1.0,
    bounds_info: dict = None
):
    """TrimeshオブジェクトからPlotly 3Dメッシュ図を作成 (同一拡大率対応)"""
    vertices = mesh.vertices
    faces = mesh.faces
    
    x, y, z = vertices[:, 0], vertices[:, 1], vertices[:, 2]
    i, j, k = faces[:, 0], faces[:, 1], faces[:, 2]
    
    fig = go.Figure()
    
    # メッシュ表面
    mesh_trace = go.Mesh3d(
        x=x, y=y, z=z,
        i=i, j=j, k=k,
        color=color,
        opacity=0.9,
        flatshading=True,
        lighting=dict(
            ambient=0.4,
            diffuse=0.8,
            fresnel=0.2,
            specular=0.5,
            roughness=0.5
        ),
        lightposition=dict(x=100, y=200, z=150),
        name="Mesh Surface"
    )
    fig.add_trace(mesh_trace)
    
    # ワイヤーフレーム表示（面数が多すぎる場合は間引き）
    if show_wireframe and len(faces) <= 50000:
        wireframe_x = []
        wireframe_y = []
        wireframe_z = []
        
        # エッジの描画
        edges = mesh.edges_unique
        if len(edges) > 15000:
            step = len(edges) // 15000
            edges = edges[::step]
            
        for edge in edges:
            p1, p2 = vertices[edge[0]], vertices[edge[1]]
            wireframe_x.extend([p1[0], p2[0], None])
            wireframe_y.extend([p1[1], p2[1], None])
            wireframe_z.extend([p1[2], p2[2], None])
            
        wire_trace = go.Scatter3d(
            x=wireframe_x, y=wireframe_y, z=wireframe_z,
            mode='lines',
            line=dict(color='rgba(255, 255, 255, 0.3)', width=1),
            name="Wireframe",
            hoverinfo='none'
        )
        fig.add_trace(wire_trace)

    # カメラとバウンディング設定 (同一拡大率の実現)
    scene_dict = dict(
        xaxis=dict(visible=False, backgroundcolor="rgba(0,0,0,0)"),
        yaxis=dict(visible=False, backgroundcolor="rgba(0,0,0,0)"),
        zaxis=dict(visible=False, backgroundcolor="rgba(0,0,0,0)"),
        aspectmode='cube'
    )

    if bounds_info:
        cx, cy, cz = bounds_info['center']
        max_extent = bounds_info['max_extent']
        # 拡大率 zoom_scale に基づき表示範囲を計算
        span = (max_extent * 0.6) / max(0.1, zoom_scale)
        scene_dict['xaxis']['range'] = [cx - span, cx + span]
        scene_dict['yaxis']['range'] = [cy - span, cy + span]
        scene_dict['zaxis']['range'] = [cz - span, cz + span]

    # カメラ視点 (ズーム制御)
    eye_distance = 1.6 / max(0.1, zoom_scale)
    camera_dict = dict(
        eye=dict(x=eye_distance, y=eye_distance, z=eye_distance)
    )

    fig.update_layout(
        title=dict(text=title, x=0.5, font=dict(size=16, color="#F8FAFC")),
        scene=scene_dict,
        scene_camera=camera_dict,
        margin=dict(l=0, r=0, b=0, t=40),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        showlegend=False,
        height=480
    )
    return fig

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
    st.header("⚙️ 3D表示オプション")
    show_wireframe = st.checkbox("ワイヤーフレームを表示", value=False)
    
    st.markdown("---")
    st.markdown("""
    <div style="font-size: 0.8rem; color: #64748B;">
        💡 <b>運用コスト</b>: 0円 (完全ローカル処理)<br>
        ⚙️ <b>アルゴリズム</b>: QEM (Quadric Decimation)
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
        default_density = orig_density * 0.3  # デフォルト70%削減
        
        target_density = st.slider(
            "目標メッシュ密度 (facets / mm²)",
            min_value=float(min_density),
            max_value=float(max_density),
            value=float(default_density),
            step=float((max_density - min_density) / 200),
            format="%.4f"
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

        # 共通のバウンディングボックス・スケール情報を算出 (同一拡大率の基準)
        orig_bounds = orig_mesh.bounds
        center = (orig_bounds[0] + orig_bounds[1]) / 2.0
        max_extent = float(np.max(orig_mesh.extents))
        bounds_info = {
            'center': center,
            'max_extent': max_extent
        }

        # 3D ビューアー描画 (並列比較)
        v_col1, v_col2 = st.columns(2)
        
        # セッション状態での拡大率保持
        if "sync_zoom" not in st.session_state:
            st.session_state.sync_zoom = 1.0

        with v_col1:
            fig_orig = create_3d_mesh_fig(
                orig_mesh,
                f"元メッシュ ({orig_faces:,} 面 / {orig_density:.3f} f/mm²)",
                color="#3B82F6",
                show_wireframe=show_wireframe,
                zoom_scale=st.session_state.sync_zoom,
                bounds_info=bounds_info
            )
            st.plotly_chart(fig_orig, use_container_width=True)
            
        with v_col2:
            fig_remesh = create_3d_mesh_fig(
                remeshed_mesh,
                f"QEMリメッシュ済 ({rem_faces:,} 面 / {rem_density:.3f} f/mm²)",
                color="#10B981",
                show_wireframe=show_wireframe,
                zoom_scale=st.session_state.sync_zoom,
                bounds_info=bounds_info
            )
            st.plotly_chart(fig_remesh, use_container_width=True)

        # 3Dビューアー下部に同一拡大率制御用のスライダーを追加
        st.markdown("""
        <div style="background: rgba(30, 41, 59, 0.5); padding: 1rem 1.25rem; border-radius: 10px; border: 1px solid rgba(59, 130, 246, 0.3); margin-top: 0.5rem; margin-bottom: 1.5rem;">
            <div style="font-weight: 600; color: #60A5FA; margin-bottom: 0.3rem;">
                🔍 3D比較ビューアー 同一拡大率コントロール
            </div>
            <div style="font-size: 0.85rem; color: #94A3B8; margin-bottom: 0.5rem;">
                左右の元データとリメッシュデータを全く同じ縮尺・視野スケールで同時にズーム比較します。
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        zoom_input = st.slider(
            "拡大率 (Zoom Level)",
            min_value=0.3,
            max_value=3.5,
            value=float(st.session_state.sync_zoom),
            step=0.1,
            format="%.1fx",
            key="zoom_slider_input"
        )
        
        # 拡大率変更時に自動リロード
        if zoom_input != st.session_state.sync_zoom:
            st.session_state.sync_zoom = zoom_input
            st.rerun()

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
            
            st.download_button(
                label=f"⬇️ {default_output_filename} をダウンロード",
                data=remeshed_bytes,
                file_name=default_output_filename,
                mime="application/sla",
                use_container_width=True
            )
