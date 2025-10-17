"""
agents/manim_agent.py
=====================
Specialized agent for generating Manim animation scripts
Improved robustness:
- Stronger prompt to avoid 2D tuples and VGroup list syntax
- Better code fence cleaning
- More robust fixes for common mistakes (floats, negatives)
- Basic AST-based syntax validation and best-effort repairs
"""

import re
import ast
from dotenv import load_dotenv
from typing import Optional
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate
from langchain.callbacks import get_openai_callback
import logging

logger = logging.getLogger(__name__)

load_dotenv()


def _is_valid_python(code: str) -> bool:
    """Return True if code parses as Python AST (quick syntax check)."""
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


class ManimGeneratorAgent:
    """Intelligent agent for generating Manim scripts with best practices"""

    def __init__(self):
        # Strengthened prompt: explicitly forbid 2D tuples and show correct coordinate examples.
        self.template = PromptTemplate(
            input_variables=["concept", "detail_level", "duration"],
            template=(
                "You are an expert Manim animation script writer. Create a high-quality, "
                "educational Manim Community Edition script that runs without syntax errors.\n\n"
                "CONCEPT: {concept}\n"
                "DETAIL LEVEL: {detail_level}\n"
                "TARGET DURATION: {duration} seconds\n\n"
                "CRITICAL REQUIREMENTS (follow exactly):\n"
                "1. File must start with: from manim import *\n"
                "2. Also include: import numpy as np\n"
                "3. Define: class ConceptScene(Scene):\n"
                "4. Implement: def construct(self):\n"
                "5. Coordinates: NEVER use 2D tuples like (x, y). ALWAYS use either constants "
                "(UP, DOWN, LEFT, RIGHT, ORIGIN) or np.array([x, y, z]) where z is 0 for 2D.\n"
                "   Example: np.array([1.0, 2.0, 0])\n"
                "6. VGroup usage: VGroup(obj1, obj2) (do NOT pass a single list). If you need to unpack a list, use VGroup(*my_list).\n"
                "7. Only use animations from: Write, FadeIn, FadeOut, Create, Transform, ReplacementTransform, AnimationGroup, Succession\n"
                "8. After an animation group (one or more plays), include a self.wait(seconds) — 1 or 2 seconds is fine.\n"
                "9. Use only these named colors: BLUE, RED, GREEN, YELLOW, PURPLE, ORANGE. Avoid hex colors.\n"
                "10. Add text labels with Text() or MathTex(). Make variable names descriptive.\n\n"
                "STRUCTURE EXAMPLE (must match runtime expectations):\n"
                "```python\n"
                "from manim import *\n"
                "import numpy as np\n\n"
                "class ConceptScene(Scene):\n"
                "    def construct(self):\n"
                "        # Step 1: Introduction\n"
                "        title = Text(\"Concept Name\", font_size=48)\n"
                "        self.play(Write(title))\n"
                "        self.wait(2)\n"
                "        self.play(FadeOut(title))\n"
                "```\n\n"
                "BEST PRACTICES:\n"
                "- Use descriptive variable names\n"
                "- Add comments for each major step\n"
                "- Keep code syntactically valid Python\n"
                "OUTPUT: Only valid Python code, no explanations, no markdown, and do not wrap in triple backticks."
            )
        )

    async def generate(self, concept: str, detail_level: str, duration: int, model: str) -> Optional[str]:
        """Generate Manim script asynchronously and apply rule-based fixes/validation"""
        try:
            llm = self._get_model(model)

            # Generate script
            chain = self.template | llm
            response = await chain.ainvoke({
                "concept": concept,
                "detail_level": detail_level,
                "duration": duration
            })

            script = self._clean_code(response.content)

            # Post-processing
            script = self._ensure_imports(script)
            script = self._fix_common_issues(script)

            # Validate syntax; if invalid, attempt a second pass of fixes
            if not _is_valid_python(script):
                logger.warning("Generated script failed syntax check; attempting additional fixes")
                script = self._attempt_syntax_repair(script)

            # Final validation
            if not _is_valid_python(script):
                logger.error("Final script still has syntax errors after fixes")
                # Return script anyway (repair agent should catch remaining issues)
            else:
                logger.info("Generated script passes basic syntax validation")

            logger.info(f"Generated script for concept: {concept[:60]}")
            return script

        except Exception as e:
            logger.error(f"Generation failed: {e}", exc_info=True)
            return None

    def _get_model(self, model_name: str):
        """Get the appropriate LLM model instance"""
        # Keep low randomness
        return ChatGoogleGenerativeAI(model=model_name, temperature=0.1)

    def _clean_code(self, code: str) -> str:
        """Remove markdown code fences and extraneous leading/trailing content"""
        if code is None:
            return ""
        # Remove triple backticks (with or without language)
        code = re.sub(r"^```(?:python)?\s*", "", code.strip())
        code = re.sub(r"\s*```$", "", code.strip())
        # If the model printed explanations, try to extract the first python block
        # Look for "from manim import" and return from there
        idx = code.find("from manim import")
        if idx != -1:
            return code[idx:].strip()
        return code.strip()

    def _ensure_imports(self, code: str) -> str:
        """Ensure proper imports exist at top without duplication"""
        lines = code.splitlines()
        # Check whether imports exist anywhere near top
        has_manim = any(re.match(r'\s*from\s+manim\s+import', ln) for ln in lines[:10])
        has_numpy = any(re.match(r'\s*import\s+numpy', ln) for ln in lines[:10])

        imports = []
        if not has_manim:
            imports.append("from manim import *")
        if not has_numpy:
            imports.append("import numpy as np")

        if imports:
            # Avoid inserting duplicates if they appear later in file
            code = '\n'.join(imports) + '\n\n' + code.lstrip()

        return code

    def _fix_common_issues(self, code: str) -> str:
        """Fix common LLM mistakes conservatively"""
        # 1) VGroup([a, b]) -> VGroup(a, b)
        code = re.sub(r'VGroup\(\s*\[\s*([^\]]+?)\s*\]\s*\)', lambda m: 'VGroup(' + m.group(1).strip() + ')', code)

        # 2) VGroup(*[a, b]) -> VGroup(a, b) (unpack list form)
        code = re.sub(r'VGroup\(\s*\*\s*\[\s*([^\]]+?)\s*\]\s*\)', lambda m: 'VGroup(' + m.group(1).strip() + ')', code)

        # 3) Convert simple 2D tuples to np.array([x, y, 0])
        # Heuristic: replace parentheses that look like numeric pairs but avoid function argument lists by requiring
        # that the tuple is standalone or used directly as an argument to methods that take coordinates.
        tuple_pattern = re.compile(
            r'(?P<prefix>(?:=|\(|,|\[|\s))'  # common left contexts
            r'\(\s*' 
            r'(?P<x>[-+]?\d*\.?\d+)\s*,\s*(?P<y>[-+]?\d*\.?\d+)\s*'
            r'\)'
        )

        def _tuple_repl(m):
            prefix = m.group('prefix')
            x = m.group('x')
            y = m.group('y')
            # keep spacing consistent
            return f"{prefix}np.array([{x}, {y}, 0])"

        code = tuple_pattern.sub(_tuple_repl, code)

        # 4) Ensure self.wait after self.play calls, but avoid adding multiple waits
        lines = code.splitlines()
        new_lines = []
        i = 0
        while i < len(lines):
            line = lines[i]
            new_lines.append(line)
            stripped = line.strip()
            if stripped.startswith("self.play(") or ".play(" in stripped:
                # look ahead to see if next non-empty line is self.wait(...)
                j = i + 1
                found_wait = False
                while j < len(lines) and lines[j].strip() == "":
                    j += 1
                if j < len(lines):
                    next_line = lines[j].strip()
                    if next_line.startswith("self.wait("):
                        found_wait = True
                if not found_wait:
                    # preserve indentation of the current line
                    indent = line[:len(line) - len(line.lstrip())]
                    new_lines.append(indent + "self.wait(1)")
            i += 1
        code = "\n".join(new_lines)

        # 5) Strip trailing whitespace and normalize newlines
        code = "\n".join([ln.rstrip() for ln in code.splitlines()])

        return code

    def _attempt_syntax_repair(self, code: str) -> str:
        """Make a few conservative attempts to fix syntax problems"""
        # 1) Ensure final newline
        code = code.rstrip() + "\n"

        # 2) Ensure the file contains a class inheriting from Scene and a construct() method
        if "class " in code and "Scene" not in code:
            # Try to amend class header to inherit Scene if it's missing
            code = re.sub(r'class\s+(\w+)\s*:', r'class \1(Scene):', code)

        if "def construct" not in code:
            # attempt to add a pass construct at end of first class found
            class_match = re.search(r'(class\s+\w+\([^\)]*\):)', code)
            if class_match:
                insert_at = class_match.end()
                # insert a simple construct that does nothing if absent
                construct_def = "\n    def construct(self):\n        pass\n"
                code = code[:insert_at] + construct_def + code[insert_at:]

        # 3) As last resort, try to remove stray non-ascii or unusual control characters
        code = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', code)

        return code


# Synchronous wrapper for backward compatibility
class ManimGeneratorAgentSync:
    def __init__(self):
        self.agent = ManimGeneratorAgent()

    def generate(self, concept: str, detail_level: str, duration: int, model: str) -> Optional[str]:
        import asyncio
        return asyncio.run(self.agent.generate(concept, detail_level, duration, model))
