#!/usr/bin/env python3
"""
setup.py
========
Quick setup and verification script
"""

import os
import sys
import subprocess
from pathlib import Path

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'

def print_status(message, status="info"):
    colors = {
        "info": Colors.BLUE,
        "success": Colors.GREEN,
        "error": Colors.RED,
        "warning": Colors.YELLOW
    }
    color = colors.get(status, Colors.BLUE)
    print(f"{color}[{status.upper()}]{Colors.END} {message}")

def check_command(command):
    """Check if command exists"""
    try:
        subprocess.run([command, "--version"], 
                      capture_output=True, 
                      check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False

def check_python_version():
    """Check Python version"""
    print_status("Checking Python version...")
    version = sys.version_info
    if version.major == 3 and version.minor >= 11:
        print_status(f"Python {version.major}.{version.minor} ✓", "success")
        return True
    else:
        print_status(f"Python 3.11+ required (found {version.major}.{version.minor})", "error")
        return False

def check_dependencies():
    """Check system dependencies"""
    print_status("Checking system dependencies...")
    
    deps = {
        "ffmpeg": "FFmpeg",
        "pdflatex": "LaTeX"
    }
    
    missing = []
    for cmd, name in deps.items():
        if check_command(cmd):
            print_status(f"  {name} ✓", "success")
        else:
            print_status(f"  {name} ✗", "error")
            missing.append(name)
    
    return len(missing) == 0, missing

def create_directories():
    """Create required directories"""
    print_status("Creating directories...")
    dirs = ["media", "cache", "temp", "logs", "agents", "core", "utils"]
    
    for dir_name in dirs:
        Path(dir_name).mkdir(exist_ok=True)
        print_status(f"  {dir_name}/ ✓", "success")

def create_init_files():
    """Create __init__.py files"""
    print_status("Creating __init__.py files...")
    for dir_name in ["agents", "core", "utils"]:
        init_file = Path(dir_name) / "__init__.py"
        if not init_file.exists():
            init_file.touch()
        print_status(f"  {dir_name}/__init__.py ✓", "success")

def check_env_file():
    """Check .env file"""
    print_status("Checking environment configuration...")
    env_file = Path(".env")
    
    if not env_file.exists():
        print_status("  .env file not found", "warning")
        print_status("  Creating from template...", "info")
        
        env_template = """# API Keys (REQUIRED - Add your keys here)
OPENAI_API_KEY=your_openai_api_key_here
GOOGLE_API_KEY=your_google_api_key_here

# Redis Configuration (Optional)
REDIS_HOST=localhost
REDIS_PORT=6379

# Application Settings
MAX_WORKERS=4
RENDER_TIMEOUT=180
CACHE_TTL=86400

# Manim Settings
MANIM_WORKERS=4
MANIM_OUTPUT_DIR=./media
"""
        with open(".env", "w") as f:
            f.write(env_template)
        
        print_status("  .env file created - PLEASE ADD YOUR API KEYS!", "warning")
        return False
    else:
        # Check if keys are set
        with open(".env", "r") as f:
            content = f.read()
            if "your_openai_api_key_here" in content or "your_google_api_key_here" in content:
                print_status("  API keys not configured!", "warning")
                return False
        
        print_status("  .env file configured ✓", "success")
        return True

def install_python_packages():
    """Install Python packages"""
    print_status("Installing Python packages...")
    
    requirements = [
        "streamlit>=1.28.0",
        "langchain>=0.1.0",
        "langchain-google-genai>=1.0.0",
        "langchain-openai>=0.0.5",
        "python-dotenv>=1.0.0",
        "redis>=5.0.0",
        "numpy>=1.24.0",
        "manim>=0.18.0",
        "psutil>=5.9.0"
    ]
    
    for package in requirements:
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", package],
                         capture_output=True, check=True)
            print_status(f"  {package.split('>=')[0]} ✓", "success")
        except subprocess.CalledProcessError:
            print_status(f"  {package.split('>=')[0]} ✗", "error")
            return False
    
    return True

def main():
    print("\n" + "="*60)
    print("  Script2Scene Pro - Setup & Verification")
    print("="*60 + "\n")
    
    # Check Python version
    if not check_python_version():
        print_status("Setup failed: Python version requirement not met", "error")
        return 1
    
    # Check system dependencies
    deps_ok, missing = check_dependencies()
    if not deps_ok:
        print_status(f"Missing dependencies: {', '.join(missing)}", "warning")
        print_status("Install them using your package manager:", "info")
        print_status("  Ubuntu/Debian: sudo apt-get install ffmpeg texlive", "info")
        print_status("  macOS: brew install ffmpeg mactex", "info")
    
    # Create directories
    create_directories()
    create_init_files()
    
    # Check environment
    env_ok = check_env_file()
    if not env_ok:
        print_status("\n⚠️  Please configure your API keys in .env file", "warning")
        print_status("Then run this script again", "info")
        return 1
    
    # Install packages
    if "--skip-install" not in sys.argv:
        if not install_python_packages():
            print_status("Package installation failed", "error")
            return 1
    
    # Final check
    print("\n" + "="*60)
    print_status("Setup complete!", "success")
    print("\n📝 Next steps:")
    print("  1. Ensure your API keys are set in .env")
    print("  2. Run: streamlit run app.py")
    print("  3. Open http://localhost:8501 in your browser")
    print("\n" + "="*60 + "\n")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())


# =============================================================================
# test_system.py - System tests
# =============================================================================

"""
test_system.py
==============
Test the complete system
"""

import asyncio
import pytest
from agents.manim_agent import ManimGeneratorAgent
from agents.repair_agent import ScriptRepairAgent
from agents.optimizer_agent import OptimizationAgent
from core.cache_manager import CacheManager
from core.renderer import AsyncRenderer
from core.validator import ScriptValidator
from pathlib import Path

@pytest.fixture
def temp_dir(tmp_path):
    """Create temporary directory"""
    return tmp_path

@pytest.fixture
def cache_manager(temp_dir):
    """Create cache manager"""
    return CacheManager(cache_dir=temp_dir / "cache", use_redis=False)

@pytest.fixture
def validator():
    """Create validator"""
    return ScriptValidator()

# Test Generator Agent
@pytest.mark.asyncio
async def test_generator_agent():
    """Test script generation"""
    agent = ManimGeneratorAgent()
    
    script = await agent.generate(
        concept="Show a circle transforming into a square",
        detail_level="Basic",
        duration=30,
        model="gpt-4o-mini"
    )
    
    assert script is not None
    assert "from manim import *" in script
    assert "class" in script
    assert "Scene" in script

# Test Validator
def test_validator_valid_script(validator):
    """Test validation with valid script"""
    script = """
from manim import *

class TestScene(Scene):
    def construct(self):
        circle = Circle()
        self.play(Create(circle))
        self.wait()
"""
    
    is_valid, errors, scenes = validator.validate(script)
    assert is_valid
    assert len(errors) == 0
    assert "TestScene" in scenes

def test_validator_invalid_script(validator):
    """Test validation with invalid script"""
    script = """
class TestScene:
    def construct(self):
        circle = Circle()
"""
    
    is_valid, errors, scenes = validator.validate(script)
    assert not is_valid
    assert len(errors) > 0

# Test Cache Manager
def test_cache_set_get(cache_manager):
    """Test cache operations"""
    concept = "Test concept"
    model = "gpt-4o-mini"
    script = "from manim import *\n\nclass Test(Scene):\n    pass"
    
    # Set
    result = cache_manager.set(concept, model, script)
    assert result
    
    # Get
    cached = cache_manager.get(concept, model)
    assert cached == script

def test_cache_miss(cache_manager):
    """Test cache miss"""
    cached = cache_manager.get("nonexistent", "model")
    assert cached is None

# Integration Test
@pytest.mark.asyncio
@pytest.mark.slow
async def test_full_generation_pipeline():
    """Test complete generation pipeline"""
    generator = ManimGeneratorAgent()
    validator = ScriptValidator()
    repair = ScriptRepairAgent()
    
    # Generate
    script = await generator.generate(
        concept="Simple circle animation",
        detail_level="Basic",
        duration=10,
        model="gpt-4o-mini"
    )
    
    assert script is not None
    
    # Validate
    is_valid, errors, scenes = validator.validate(script)
    
    # Repair if needed
    if not is_valid:
        script = await repair.repair(script, errors)
        is_valid, errors, scenes = validator.validate(script)
    
    assert is_valid
    assert len(scenes) > 0

if __name__ == "__main__":
    pytest.main([__file__, "-v"])


# =============================================================================
# run.sh - Quick start script
# =============================================================================

"""
#!/bin/bash
# run.sh - Quick start script for Script2Scene Pro

set -e

echo "🎬 Starting Script2Scene Pro..."

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Check if dependencies are installed
if [ ! -f ".setup_complete" ]; then
    echo "Running first-time setup..."
    python setup.py
    touch .setup_complete
fi

# Check .env file
if [ ! -f ".env" ]; then
    echo "❌ .env file not found!"
    echo "Please create .env file with your API keys"
    exit 1
fi

# Start application
echo "✅ Starting application..."
streamlit run app.py --server.port=8501 --server.address=0.0.0.0

"""