"""
agents/repair_agent.py
======================
Specialized agent for repairing Manim scripts with errors.

Improvements:
- More robust pattern fixes (floats/negatives, VGroup unpacking)
- Conservative automatic repair followed by optional LLM repair for complex errors
- AST-based syntax sanity checks; attempt basic repairs before calling LLM
"""

import re
import ast
from typing import List, Optional
# from langchain_google_generativeai import ChatGoogleGenerativeAI  # placeholder for type
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate
import logging
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()


def _is_valid_python(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


class ScriptRepairAgent:
    """Agent specialized in fixing Manim script errors"""

    def __init__(self):
        self.repair_template = PromptTemplate(
            input_variables=["script", "errors"],
            template="""You are a Manim script debugging expert. Fix the errors in this script while preserving intent.

ERRORS FOUND:
{errors}

ORIGINAL SCRIPT:
{script}

FIXING RULES:
1. Address ALL listed errors
2. Maintain the original intent and structure
3. Use proper 3D coordinates: np.array([x, y, z]) or ORIGIN, UP, DOWN, LEFT, RIGHT
4. Fix VGroup syntax: VGroup(a, b, c) not VGroup([a, b, c]). Using VGroup(*my_list) is allowed.
5. Ensure class inherits from Scene
6. Ensure construct method exists
7. Fix common syntax errors conservatively
8. Add missing imports if needed
9. Fix deprecated method calls and rename to their modern CE equivalents
10. Ensure all animations are valid and calls use proper kwargs

COMMON FIXES:
- 2D tuples -> np.array([x, y, 0])
- VGroup([list]) -> VGroup(a, b) or VGroup(*list)
- Missing 'from manim import *' and 'import numpy as np'
- Wrong class inheritance
- Invalid method calls

OUTPUT: ONLY the complete fixed Python code, no explanations or markdown."""
        )

        # Conservative regex patterns for automatic fixes
        self.syntax_patterns = {
            'vgroup_list': (r'VGroup\(\s*\[\s*([^\]]+?)\s*\]\s*\)', r'VGroup(\1)'),
            'vgroup_star_list': (r'VGroup\(\s*\*\s*\[\s*([^\]]+?)\s*\]\s*\)', r'VGroup(\1)'),
            # tuple of two numbers (floats or ints, may be negative)
            'tuple_2d': (r'(?P<prefix>(?:=|\(|,|\[|\s))\(\s*(?P<x>[-+]?\d*\.?\d+)\s*,\s*(?P<y>[-+]?\d*\.?\d+)\s*\)',
                         lambda m: f"{m.group('prefix')}np.array([{m.group('x')}, {m.group('y')}, 0])"),
            'deprecated_center': (r'\.to_center\(\)', r'.center()'),
        }

    async def repair(self, script: str, errors: List[str]) -> Optional[str]:
        """Repair script with given errors"""
        try:
            # First, try automatic fixes
            repaired = self._apply_automatic_fixes(script, errors)

            # If still invalid Python, attempt syntactic repairs
            if not _is_valid_python(repaired):
                repaired = self._basic_syntax_fixes(repaired)

            # If errors seem complex or still fail, use LLM repair
            if self._needs_llm_repair(errors) or not _is_valid_python(repaired):
                repaired = await self._llm_repair(repaired, errors)

            if not _is_valid_python(repaired):
                logger.error("Repair attempted but script still contains syntax errors")

            logger.info(f"Repaired script; reported errors: {len(errors)}")
            return repaired

        except Exception as e:
            logger.error(f"Repair failed: {e}", exc_info=True)
            return script  # Return original if repair fails

    def _apply_automatic_fixes(self, script: str, errors: List[str]) -> str:
        """Apply conservative regex-based automatic fixes"""
        # Apply explicit patterns
        for name, (pattern, replacement) in self.syntax_patterns.items():
            if callable(replacement):
                script = re.sub(pattern, replacement, script)
            else:
                script = re.sub(pattern, replacement, script)

        # Ensure imports exist in top lines
        if 'from manim import' not in script:
            script = 'from manim import *\n' + script

        if 'import numpy' not in script:
            # insert numpy import right after manim import if present
            script = script.replace('from manim import *\n', 'from manim import *\nimport numpy as np\n', 1)

        # Fix missing Scene inheritance: only modify classes that have no parentheses
        # e.g. class Foo: -> class Foo(Scene):
        script = re.sub(r'class\s+(\w+)\s*:(?!\s*#)', r'class \1(Scene):', script)

        # Add a minimal construct if missing in the first class
        if 'def construct' not in script:
            class_match = re.search(r'class\s+(\w+)\s*\([^)]*\):', script)
            if class_match:
                insert_after = class_match.end()
                construct_def = "\n    def construct(self):\n        pass\n"
                # insert conservatively
                script = script[:insert_after] + construct_def + script[insert_after:]

        return script

    def _basic_syntax_fixes(self, script: str) -> str:
        """Attempt a few simple repairs for common syntax errors"""
        # Remove non-ascii control chars
        script = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', script)

        # Ensure parentheses/colon at end of class/function headers if clear missing colon
        script = re.sub(r'(class\s+\w+\([^\)]*\))\s*\n', r'\1:\n', script)
        script = re.sub(r'(def\s+\w+\([^\)]*\))\s*\n', r'\1:\n', script)

        # If missing trailing newline, add it
        if not script.endswith('\n'):
            script += '\n'

        return script

    def _needs_llm_repair(self, errors: List[str]) -> bool:
        """Determine if errors require LLM intervention"""
        complex_keywords = [
            'logic', 'animation', 'transform', 'sequence',
            'attribute', 'undefined', 'type error', 'traceback', 'exception', 'syntax'
        ]
        joined = ' '.join(errors).lower()
        return any(keyword in joined for keyword in complex_keywords)

    async def _llm_repair(self, script: str, errors: List[str]) -> str:
        """Use LLM for complex repairs"""
        try:
            llm = ChatGoogleGenerativeAI(model='gemini-2.5-pro', temperature=0.1)
            chain = self.repair_template | llm

            response = await chain.ainvoke({
                "script": script,
                "errors": '\n'.join(f"- {err}" for err in errors)
            })

            repaired = self._clean_code(response.content)

            # Ensure imports and minimal sanity after LLM fix
            if 'from manim import' not in repaired:
                repaired = 'from manim import *\nimport numpy as np\n' + repaired
            return repaired

        except Exception as e:
            logger.error(f"LLM repair failed: {e}", exc_info=True)
            return script

    def _clean_code(self, code: str) -> str:
        """Remove markdown and clean code"""
        if code is None:
            return ""
        code = re.sub(r"^```(?:python)?\s*", "", code.strip())
        code = re.sub(r"\s*```$", "", code.strip())
        return code.strip()


class ScriptRepairAgentSync:
    """Synchronous wrapper"""
    def __init__(self):
        self.agent = ScriptRepairAgent()

    def repair(self, script: str, errors: List[str]) -> Optional[str]:
        import asyncio
        return asyncio.run(self.agent.repair(script, errors))
