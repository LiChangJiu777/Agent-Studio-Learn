"""Dynamic tool loader for custom tools.

Provides safe compilation, auto-install dependencies, and execution.
"""

import importlib
import importlib.util
import os
import re
import subprocess
import sys
from typing import Any
from app.tools.base import BaseTool

CUSTOM_TOOLS_DIR = os.path.join(os.path.dirname(__file__), "custom")


# 标准库模块列表（不会尝试安装这些）
STDLIB_MODULES = {
    "abc", "ast", "asyncio", "base64", "collections", "copy", "csv", "datetime",
    "decimal", "difflib", "enum", "functools", "glob", "hashlib", "html", "http",
    "importlib", "inspect", "io", "itertools", "json", "logging", "math", "multiprocessing",
    "operator", "os", "pathlib", "pickle", "platform", "pprint", "queue", "random",
    "re", "secrets", "shutil", "signal", "socket", "sqlite3", "string", "struct",
    "subprocess", "sys", "tempfile", "textwrap", "threading", "time", "traceback",
    "types", "typing", "unittest", "urllib", "uuid", "warnings", "weakref", "xml",
    "zipfile", "zoneinfo",
    # app.tools is our own module
    "app", "app.tools", "app.tools.base",
}


def auto_install_deps(source_code: str, quiet: bool = False) -> list[str]:
    """Parse imports from source code and install missing packages via uv.

    Args:
        source_code: The Python source code to inspect.
        quiet: If True, suppress output from subprocess.

    Returns:
        List of packages that were installed.
    """
    imports = _parse_imports(source_code)
    installed = []

    for pkg_name, import_name in imports:
        # Skip stdlib and known-local modules
        if pkg_name in STDLIB_MODULES or pkg_name.startswith("app."):
            continue
        # Skip BaseTool (already in scope)
        if import_name and import_name == "BaseTool":
            continue

        # Try importing it
        try:
            importlib.import_module(import_name or pkg_name)
            continue  # already installed
        except ImportError:
            pass

        # Install via uv
        if quiet:
            print(f"  🔄 安装依赖: {pkg_name}")
        result = subprocess.run(
            ["uv", "add", pkg_name],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode == 0:
            installed.append(pkg_name)
            if not quiet:
                print(f"  ✅ 已安装: {pkg_name}")
        else:
            if not quiet:
                print(f"  ⚠️  安装失败 {pkg_name}: {result.stderr[:200]}")

    return installed


def _parse_imports(source_code: str) -> list[tuple[str, str | None]]:
    """Parse all import statements from source code.

    Returns list of (package_name, module_or_attr) tuples.
    E.g. "import aiohttp" → ("aiohttp", None)
         "from httpx import AsyncClient" → ("httpx", "AsyncClient")
    """
    imports = []
    # import X, import X.Y
    for m in re.finditer(r"^import\s+([\w.]+(?:\s*,\s*[\w.]+)*)", source_code, re.MULTILINE):
        for name in m.group(1).split(","):
            name = name.strip().split(".")[0]  # top-level package only
            if name:
                imports.append((name, None))

    # from X import Y
    for m in re.finditer(r"^from\s+([\w.]+)\s+import", source_code, re.MULTILINE):
        pkg = m.group(1).split(".")[0]  # top-level package
        if pkg:
            imports.append((pkg, m.group(1)))

    return imports


def ensure_custom_dir():
    """Create the custom tools directory if it doesn't exist."""
    os.makedirs(CUSTOM_TOOLS_DIR, exist_ok=True)
    # Create __init__.py if missing
    init_file = os.path.join(CUSTOM_TOOLS_DIR, "__init__.py")
    if not os.path.exists(init_file):
        with open(init_file, "w") as f:
            f.write("# Custom tools package\n")


def validate_code(source_code: str) -> tuple[bool, str]:
    """Validate that the source code compiles correctly.

    Returns:
        (is_valid, error_message)
    """
    try:
        compile(source_code, "<tool>", "exec")
        return True, ""
    except SyntaxError as e:
        return False, f"语法错误: {e!s}"
    except Exception as e:
        return False, f"编译错误: {e!s}"


def save_tool_file(name: str, source_code: str) -> str:
    """Save a custom tool to disk.

    Args:
        name: Tool name (used as filename).
        source_code: The Python source code.

    Returns:
        Full path to the saved file.
    """
    ensure_custom_dir()
    file_path = os.path.join(CUSTOM_TOOLS_DIR, f"{name}.py")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(source_code)
    return file_path


def load_tool_from_source(source_code: str, tool_name: str) -> BaseTool:
    """Dynamically load a tool from source code string.

    Compiles and executes the source, then finds the BaseTool subclass.

    Args:
        source_code: Python source implementing a BaseTool subclass.
        tool_name: Unique name for the temporary module.

    Returns:
        An instance of the tool class.

    Raises:
        ValueError: If no valid tool class is found.
    """
    # Compile first
    ok, err = validate_code(source_code)
    if not ok:
        raise ValueError(err)

    # Create a new module
    module_name = f"_dynamic_tool_{tool_name}"
    spec = importlib.util.spec_from_loader(module_name, loader=None)
    if spec is None:
        raise ValueError(f"Failed to create module spec for {module_name}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module

    # Inject common modules (AI 经常忘记导入)
    _common = {
        "BaseTool": BaseTool,
        "os": __import__("os"),
        "json": __import__("json"),
        "re": __import__("re"),
        "sys": __import__("sys"),
        "math": __import__("math"),
        "time": __import__("time"),
        "uuid": __import__("uuid"),
        "pathlib": __import__("pathlib"),
        "datetime": __import__("datetime"),
        "typing": __import__("typing"),
    }
    module.__dict__.update(_common)

    # Execute the code in the module's namespace
    exec(source_code, module.__dict__)

    # Find the BaseTool subclass
    for attr_name in dir(module):
        attr = getattr(module, attr_name)
        if isinstance(attr, type) and issubclass(attr, BaseTool) and attr is not BaseTool:
            return attr()

    raise ValueError("生成的代码中没有找到继承 BaseTool 的工具类")


def delete_tool_file(name: str) -> bool:
    """Delete a custom tool file.

    Args:
        name: Tool name.

    Returns:
        True if deleted, False if not found.
    """
    file_path = os.path.join(CUSTOM_TOOLS_DIR, f"{name}.py")
    if os.path.exists(file_path):
        os.remove(file_path)
        # Also remove __pycache__
        cache_dir = os.path.join(CUSTOM_TOOLS_DIR, "__pycache__")
        cache_file = os.path.join(cache_dir, f"{name}.py")
        if os.path.exists(cache_file):
            os.remove(cache_file)
        return True
    return False
