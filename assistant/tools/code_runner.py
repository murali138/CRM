"""
Python code execution tool for calculations, data analysis, and script running.
"""
import sys
import io
import traceback
from typing import Dict, Any

def execute_python_code(code: str) -> Dict[str, Any]:
    """Executes a snippet of Python code and captures the output.
    Useful for calculations, data transformations, string processing, etc.
    """
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    redirected_output = sys.stdout = io.StringIO()
    redirected_error = sys.stderr = io.StringIO()

    # Scope for execution
    exec_globals = {
        "__builtins__": __builtins__,
        "math": __import__("math"),
        "datetime": __import__("datetime"),
        "json": __import__("json"),
        "re": __import__("re"),
        "os": __import__("os"),
    }

    try:
        # Try evaluating as an expression first (e.g., "2 ** 10" or "math.sqrt(144)")
        try:
            expr_ast = compile(code.strip(), "<string>", "eval")
            result = eval(expr_ast, exec_globals)
            if result is not None:
                print(repr(result))
        except SyntaxError:
            # If not an expression, execute as statements
            exec(code, exec_globals)

        stdout_val = redirected_output.getvalue()
        stderr_val = redirected_error.getvalue()
        return {
            "success": True,
            "stdout": stdout_val.strip(),
            "stderr": stderr_val.strip()
        }
    except Exception:
        return {
            "success": False,
            "stdout": redirected_output.getvalue().strip(),
            "stderr": traceback.format_exc().strip()
        }
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr
