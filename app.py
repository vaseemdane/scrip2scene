"""
Script2Scene Pro - Enhanced Production Version
================================================
Features:
- Multi-agent architecture for better generation
- Async processing for faster rendering
- Improved error handling and recovery
- Redis caching for scalability
- Background job queue
- Dockerized deployment ready
"""

import warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)

import streamlit as st
import os
import time
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any
import json
import hashlib
from datetime import datetime

# Import custom modules
from agents.manim_agent import ManimGeneratorAgent
from agents.repair_agent import ScriptRepairAgent
from agents.optimizer_agent import OptimizationAgent
from core.cache_manager import CacheManager
from core.renderer import AsyncRenderer
from core.validator import ScriptValidator
from utils.cleanup import cleanup_old_files
from utils.logging_config import setup_logging

# Setup logging
logger = setup_logging()

# ================= CONFIGURATION =================
class Config:
    MAX_RETRIES = 3
    RENDER_TIMEOUT = 180
    CACHE_TTL = 86400  # 24 hours
    MAX_CONCURRENT_RENDERS = 2
    CLEANUP_INTERVAL = 3600  # 1 hour
    
    # Paths
    BASE_DIR = Path(".")
    CACHE_DIR = BASE_DIR / "cache"
    MEDIA_DIR = BASE_DIR / "media"
    TEMP_DIR = BASE_DIR / "temp"
    
    # Create directories
    for dir_path in [CACHE_DIR, MEDIA_DIR, TEMP_DIR]:
        dir_path.mkdir(exist_ok=True)

config = Config()

# ================= SESSION STATE INITIALIZATION =================
def init_session_state():
    """Initialize all session state variables"""
    defaults = {
        'generation_count': 0,
        'cache_hits': 0,
        'total_errors': 0,
        'agent_retries': 0,
        'current_job_id': None,
        'render_queue': [],
        'processing': False
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_session_state()

# ================= INITIALIZE COMPONENTS =================
@st.cache_resource
def get_agents():
    """Initialize and cache agent instances"""
    try:
        generator = ManimGeneratorAgent()
        repair = ScriptRepairAgent()
        optimizer = OptimizationAgent()
        return generator, repair, optimizer
    except Exception as e:
        logger.error(f"Failed to initialize agents: {e}")
        st.error("⚠️ Failed to initialize AI agents. Check API keys in .env file.")
        st.stop()

@st.cache_resource
def get_cache_manager():
    """Initialize cache manager (supports Redis or file-based)"""
    return CacheManager(cache_dir=config.CACHE_DIR, ttl=config.CACHE_TTL)

@st.cache_resource
def get_renderer():
    """Initialize async renderer"""
    return AsyncRenderer(timeout=config.RENDER_TIMEOUT)

# Get instances
generator_agent, repair_agent, optimizer_agent = get_agents()
cache_manager = get_cache_manager()
renderer = get_renderer()
validator = ScriptValidator()

# ================= UI CONFIGURATION =================
st.set_page_config(
    page_title="🎬 Script2Scene Pro",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for better UI
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        padding: 2rem;
        border-radius: 10px;
        color: white;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: #f8f9fa;
        padding: 1rem;
        border-radius: 8px;
        border-left: 4px solid #667eea;
    }
    .stButton>button {
        width: 100%;
    }
    .status-success { color: #28a745; }
    .status-error { color: #dc3545; }
    .status-processing { color: #ffc107; }
</style>
""", unsafe_allow_html=True)

# ================= HEADER =================
col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
with col1:
    st.markdown('<div class="main-header"><h1>🎬 Script2Scene Pro</h1><p>AI-Powered Educational Animation Generator with Multi-Agent System</p></div>', unsafe_allow_html=True)
with col2:
    st.metric("🎥 Generated", st.session_state.generation_count, delta=None)
with col3:
    st.metric("⚡ Cache Hits", st.session_state.cache_hits, delta=None)
with col4:
    st.metric("🔧 Auto-Fixes", st.session_state.agent_retries, delta=None)

# ================= SIDEBAR =================
with st.sidebar:
    st.header("⚙️ Configuration")
    
    # Model Selection
    model_choice = st.selectbox(
        "AI Model",
        ["gemini-2.5-flash", "gpt-4o-mini", "gpt-4o"],
        help="Choose the AI model for script generation"
    )
    
    # Quality Settings
    quality = st.selectbox(
        "Render Quality",
        ["preview", "low", "medium", "high", "4k"],
        index=1,
        help="Higher quality = longer render time"
    )
    
    # Advanced Settings
    with st.expander("🔧 Advanced Settings"):
        use_cache = st.checkbox("Enable Caching", value=True)
        auto_repair = st.checkbox("Auto-repair Scripts", value=True)
        use_optimizer = st.checkbox("Use Optimization Agent", value=True)
        show_code = st.checkbox("Show Generated Code", value=False)
        parallel_render = st.checkbox("Parallel Rendering", value=False)
    
    # Animation Settings
    st.header("🎬 Animation Settings")
    detail_level = st.selectbox(
        "Detail Level",
        ["Basic", "Detailed", "Comprehensive"],
        index=1
    )
    
    animation_duration = st.slider(
        "Target Duration (seconds)",
        30, 180, 60,
        help="Approximate animation length"
    )
    
    # Performance
    st.header("🚀 Performance")
    st.metric("Queue Size", len(st.session_state.render_queue))
    
    if st.button("🗑️ Clear Cache"):
        cache_manager.clear_all()
        st.success("Cache cleared!")
    
    if st.button("🧹 Cleanup Old Files"):
        cleanup_old_files(config.MEDIA_DIR, max_age_hours=24)
        st.success("Cleanup complete!")

# ================= MAIN INPUT =================
st.markdown("### 🎯 Concept Input")

concept_input = st.text_area(
    "Describe your animation concept:",
    placeholder="e.g., Explain how gradient descent works in machine learning with visual examples",
    height=120,
    key="concept_input"
)

# Quick Examples
st.markdown("### 🚀 Quick Examples")
examples = [
    "How neural networks learn through backpropagation",
    "Bubble sort algorithm with step-by-step visualization",
    "The Fourier Transform explained visually",
    "DNA replication process in detail",
    "How blockchain consensus works",
    "Pythagorean theorem geometric proof",
    "Recursion in programming with visual stack",
    "Supply and demand equilibrium"
]

cols = st.columns(4)
for i, ex in enumerate(examples):
    with cols[i % 4]:
        if st.button(ex, key=f"ex_{i}", use_container_width=True):
            st.session_state.concept_input = ex
            st.rerun()

# ================= CORE GENERATION LOGIC =================
async def generate_animation(concept: str, config_dict: Dict[str, Any]) -> Optional[str]:
    """
    Main async generation pipeline with multi-agent coordination
    """
    job_id = hashlib.md5(f"{concept}{time.time()}".encode()).hexdigest()[:8]
    st.session_state.current_job_id = job_id
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    try:
        # Step 1: Check cache (10%)
        status_text.text("🔍 Checking cache...")
        progress_bar.progress(10)
        
        if config_dict['use_cache']:
            cached_script = cache_manager.get(concept, config_dict['model'])
            if cached_script:
                st.session_state.cache_hits += 1
                status_text.text("⚡ Cache hit! Using cached script...")
                progress_bar.progress(50)
                
                # Validate cached script
                is_valid, errors, scene_classes = validator.validate(cached_script)
                if is_valid:
                    return await render_and_finalize(cached_script, scene_classes[0], config_dict, progress_bar, status_text, 50)
        
        # Step 2: Generate script (30%)
        status_text.text("🤖 AI Agent generating script...")
        progress_bar.progress(30)
        
        script = await generator_agent.generate(
            concept=concept,
            detail_level=config_dict['detail_level'],
            duration=config_dict['duration'],
            model=config_dict['model']
        )
        
        if not script:
            raise Exception("Failed to generate script")
        
        # Step 3: Validate (40%)
        status_text.text("✅ Validating script...")
        progress_bar.progress(40)
        
        is_valid, errors, scene_classes = validator.validate(script)
        
        # Step 4: Auto-repair if needed (50%)
        if not is_valid and config_dict['auto_repair']:
            status_text.text("🔧 Repair Agent fixing issues...")
            progress_bar.progress(50)
            
            for attempt in range(config.MAX_RETRIES):
                script = await repair_agent.repair(script, errors)
                is_valid, errors, scene_classes = validator.validate(script)
                
                if is_valid:
                    st.session_state.agent_retries += 1
                    break
            
            if not is_valid:
                raise Exception(f"Script repair failed after {config.MAX_RETRIES} attempts: {errors}")
        
        # Step 5: Optimize (60%)
        if config_dict['use_optimizer']:
            status_text.text("⚡ Optimization Agent enhancing script...")
            progress_bar.progress(60)
            script = await optimizer_agent.optimize(script)
        
        # Step 6: Cache the successful script
        if config_dict['use_cache']:
            cache_manager.set(concept, config_dict['model'], script)
        
        # Step 7: Render
        return await render_and_finalize(script, scene_classes[0], config_dict, progress_bar, status_text, 70)
        
    except Exception as e:
        logger.error(f"Generation failed for job {job_id}: {e}")
        status_text.text(f"❌ Error: {str(e)}")
        st.error(f"Generation failed: {e}")
        st.session_state.total_errors += 1
        return None
    finally:
        st.session_state.processing = False

async def render_and_finalize(script: str, scene_class: str, config_dict: Dict, progress_bar, status_text, start_progress: int):
    """Handle rendering and finalization"""
    
    # Save script
    script_path = config.TEMP_DIR / f"concept_{st.session_state.current_job_id}.py"
    script_path.write_text(script, encoding='utf-8')
    
    if config_dict['show_code']:
        with st.expander("📝 Generated Script"):
            st.code(script, language="python")
    
    # Render
    status_text.text(f"🎬 Rendering in {config_dict['quality']} quality...")
    progress_bar.progress(start_progress)
    
    video_path = await renderer.render(
        script_path=str(script_path),
        scene_class=scene_class,
        quality=config_dict['quality'],
        progress_callback=lambda p: progress_bar.progress(start_progress + int(p * 0.3))
    )
    
    if video_path:
        progress_bar.progress(100)
        status_text.text("✅ Complete!")
        return video_path
    else:
        raise Exception("Rendering failed")

# ================= GENERATE BUTTON =================
if concept_input and st.button("🚀 Generate Animation", type="primary", use_container_width=True, disabled=st.session_state.processing):
    
    st.session_state.processing = True
    start_time = time.time()
    
    config_dict = {
        'model': model_choice,
        'quality': quality,
        'use_cache': use_cache,
        'auto_repair': auto_repair,
        'use_optimizer': use_optimizer,
        'show_code': show_code,
        'detail_level': detail_level,
        'duration': animation_duration
    }
    
    # Run async generation
    video_path = asyncio.run(generate_animation(concept_input, config_dict))
    
    if video_path and Path(video_path).exists():
        elapsed = time.time() - start_time
        
        st.success(f"✅ Animation generated in {elapsed:.1f}s!")
        st.session_state.generation_count += 1
        
        # Display video
        col1, col2 = st.columns([3, 1])
        with col1:
            st.video(video_path)
        with col2:
            st.metric("Render Time", f"{elapsed:.1f}s")
            with open(video_path, "rb") as vf:
                st.download_button(
                    "⬇️ Download Video",
                    vf,
                    f"animation_{st.session_state.current_job_id}.mp4",
                    "video/mp4",
                    use_container_width=True
                )
    else:
        st.error("❌ Failed to generate animation. Please try again.")
    
    st.session_state.processing = False

# ================= FOOTER =================
st.markdown("---")
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown("**Script2Scene Pro v2.0** - Multi-Agent AI Animation System")
with col2:
    st.markdown("Powered by LangChain + Manim")
with col3:
    if st.session_state.processing:
        st.markdown('<span class="status-processing">🔄 Processing...</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="status-success">✅ Ready</span>', unsafe_allow_html=True)