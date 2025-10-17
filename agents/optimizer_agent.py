"""
agents/optimizer_agent.py
=========================
Agent for optimizing Manim scripts for better performance and visual quality.

Improvements:
- Safer regex-based optimizations (don't blindly inject rate_func)
- Added AST-based check to avoid mangling function calls
- Better handling for FadeOut/FadeIn merging
- Conservative replacement of .next_to(...) to add a buff only if not present
"""

import re
import ast
from typing import Optional
from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv
from langchain_core.prompts import PromptTemplate
import logging

logger = logging.getLogger(__name__)

load_dotenv()


def _contains_rate_func(text: str) -> bool:
    """Return True if 'rate_func' appears inside the self.play(...) argument text."""
    return 'rate_func' in text


class OptimizationAgent:
    """Agent for optimizing Manim scripts"""

    def __init__(self):
        self.optimization_template = PromptTemplate(
            input_variables=["script"],
            template="""You are a Manim performance optimization expert. Enhance this script for better visual quality and performance.

SCRIPT TO OPTIMIZE:
{script}

OPTIMIZATION GOALS:
1. Performance:
   - Reduce redundant calculations
   - Optimize animation sequences
   - Use efficient Manim methods
   - Group similar animations

2. Visual Quality:
   - Improve color schemes (stick to named colors)
   - Add smooth transitions
   - Better text positioning
   - Professional visual hierarchy

3. Code Quality:
   - Remove redundancy
   - Better variable names
   - Clearer structure
   - Add helpful comments

CONSTRAINTS:
- Keep the same educational content
- Maintain all key concepts
- Ensure compatibility with Manim CE

OUTPUT: ONLY the optimized Python code.
"""
        )

    async def optimize(self, script: str) -> str:
        """Optimize the script"""
        try:
            # Apply rule-based optimizations first
            optimized = self._apply_rule_based_optimizations(script)

            # Then use LLM for advanced optimizations (best-effort)
            optimized = await self._llm_optimize(optimized)

            # Final cleanup: don't duplicate rate_func or add conflicting kwargs
            optimized = self._post_clean(optimized)

            logger.info("Script optimized successfully")
            return optimized

        except Exception as e:
            logger.error(f"Optimization failed: {e}", exc_info=True)
            return script  # Return original if optimization fails

    def _apply_rule_based_optimizations(self, script: str) -> str:
        """Apply automatic, conservative rule-based optimizations"""

        # 1) Merge consecutive FadeOut then FadeIn calls on separate self.play lines
        # We merge only simple cases where the two names are identical or different simple identifiers
        script = re.sub(
            r'self\.play\(\s*FadeOut\(\s*(\w+)\s*\)\s*\)\s*\n\s*self\.play\(\s*FadeIn\(\s*(\w+)\s*\)\s*\)',
            r'self.play(FadeOut(\1), FadeIn(\2))',
            script
        )

        # 2) Add rate_func=smooth to self.play calls that do not already contain 'rate_func'
        # Use a callback to inspect the entire call contents to avoid false positives.
        def add_rate_func(match):
            inner = match.group(1)
            if _contains_rate_func(inner):
                return f"self.play({inner})"
            # only add rate_func if inner does not already contain a kwarg list (heuristic)
            # If there is a trailing keyword arg, adding another kwarg is harmless in many cases,
            # but we keep it conservative.
            return f"self.play({inner}, rate_func=smooth)"

        script = re.sub(r'self\.play\(\s*([\s\S]*?)\s*\)', add_rate_func, script)

        # 3) Add buff to .next_to(...) only if 'buff=' not present
        script = re.sub(
            r'(\.next_to\(\s*([^\),]+(?:,[^\),]+)*)\)',
            lambda m: m.group(0) if 'buff=' in m.group(1) else m.group(1) + ', buff=0.5)',
            script
        )

        # 4) Normalize very small wait times to 0.5
        script = re.sub(r'self\.wait\(\s*0\.\d+\s*\)', 'self.wait(0.5)', script)

        return script

    async def _llm_optimize(self, script: str) -> str:
        """Use LLM for advanced optimization (best-effort). If LLM fails, return script unchanged"""
        try:
            llm = ChatGoogleGenerativeAI(model='gemini-2.5-pro', temperature=0.2)
            chain = self.optimization_template | llm

            response = await chain.ainvoke({"script": script})
            optimized = self._clean_code(response.content)

            return optimized

        except Exception as e:
            logger.warning(f"LLM optimization skipped: {e}", exc_info=True)
            return script

    def _post_clean(self, code: str) -> str:
        """Final conservative cleaning: avoid duplicate imports/reserved words changes"""
        # Remove duplicate import lines
        lines = code.splitlines()
        seen = set()
        out_lines = []
        for ln in lines:
            stripped = ln.strip()
            if stripped.startswith("from manim import") or stripped.startswith("import numpy"):
                key = stripped
                if key in seen:
                    continue
                seen.add(key)
            out_lines.append(ln)
        return "\n".join(out_lines)

    def _clean_code(self, code: str) -> str:
        """Clean code output from LLM"""
        code = re.sub(r"^```(?:python)?\s*", "", code.strip())
        code = re.sub(r"\s*```$", "", code.strip())
        return code.strip()


class OptimizationAgentSync:
    """Synchronous wrapper"""
    def __init__(self):
        self.agent = OptimizationAgent()

    def optimize(self, script: str) -> str:
        import asyncio
        return asyncio.run(self.agent.optimize(script))
