"""
core/validator.py
=================
Validates Manim scripts for common errors
"""

import ast
from typing import Tuple, List
import logging

logger = logging.getLogger(__name__)

class ScriptValidator:
    """Validates Manim scripts"""
    
    def validate(self, code: str) -> Tuple[bool, List[str], List[str]]:
        """
        Validate Manim script
        
        Returns:
            (is_valid, errors, scene_classes)
        """
        errors = []
        scene_classes = []
        
        # Check for empty code
        if not code or not code.strip():
            return False, ["Empty script"], []
        
        # Check for basic imports
        if 'from manim import' not in code and 'import manim' not in code:
            errors.append("Missing 'from manim import *'")
        
        # Parse AST
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, [f"Syntax Error at line {e.lineno}: {e.msg}"], []
        except Exception as e:
            return False, [f"Parse Error: {str(e)}"], []
        
        # Validate structure
        has_scene_class = False
        
        for node in ast.walk(tree):
            # Check for Scene classes
            if isinstance(node, ast.ClassDef):
                # Check if inherits from Scene
                for base in node.bases:
                    base_name = self._get_base_name(base)
                    if base_name == 'Scene':
                        has_scene_class = True
                        scene_classes.append(node.name)
                        
                        # Check for construct method
                        has_construct = any(
                            isinstance(n, ast.FunctionDef) and n.name == 'construct'
                            for n in node.body
                        )
                        
                        if not has_construct:
                            errors.append(f"Class {node.name} missing 'construct' method")
        
        if not has_scene_class:
            errors.append("No class inheriting from Scene found")
        
        # Additional checks
        self._check_common_issues(tree, errors)
        
        is_valid = len(errors) == 0
        
        if is_valid:
            logger.info(f"Validation passed. Found scenes: {scene_classes}")
        else:
            logger.warning(f"Validation failed: {errors}")
        
        return is_valid, errors, scene_classes
    
    def _get_base_name(self, base) -> str:
        """Extract base class name from AST node"""
        if isinstance(base, ast.Name):
            return base.id
        elif isinstance(base, ast.Attribute):
            return base.attr
        return ""
    
    def _check_common_issues(self, tree: ast.AST, errors: List[str]):
        """Check for common issues"""
        
        for node in ast.walk(tree):
            # Check for VGroup with list
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == 'VGroup':
                    if len(node.args) == 1 and isinstance(node.args[0], ast.List):
                        errors.append("VGroup should not take a list: use VGroup(a, b) not VGroup([a, b])")
            
            # Check for deprecated methods (simplified check)
            if isinstance(node, ast.Attribute):
                if node.attr in ['to_center']:
                    errors.append(f"Deprecated method: {node.attr} (use .center() instead)")


class QuickValidator:
    """Lightweight validator for quick checks"""
    
    @staticmethod
    def quick_validate(code: str) -> bool:
        """Quick validation without detailed errors"""
        if not code or not code.strip():
            return False
        
        try:
            tree = ast.parse(code)
            
            # Check for Scene class
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    for base in node.bases:
                        if hasattr(base, 'id') and base.id == 'Scene':
                            return True
                        if hasattr(base, 'attr') and base.attr == 'Scene':
                            return True
            
            return False
            
        except:
            return False