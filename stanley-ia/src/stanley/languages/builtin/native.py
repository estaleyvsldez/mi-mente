"""C y C++ — nivel B."""

from stanley.languages.spec import LanguageSpec, Tier
from stanley.tools.spec import ToolRole as R
from stanley.tools.spec import ToolSpec, tool

TOOLS: tuple[ToolSpec, ...] = (
    tool("gcc", "GCC (C)", {R.COMPILER}, "gcc"),
    tool("g++", "GCC (C++)", {R.COMPILER}, "g++"),
    tool("clang", "Clang (C)", {R.COMPILER}, "clang"),
    tool("clang++", "Clang (C++)", {R.COMPILER}, "clang++"),
    tool("msvc", "MSVC (cl.exe)", {R.COMPILER}, "cl", version_args=()),
    tool("clang-format", "clang-format", {R.FORMATTER}, "clang-format"),
    tool("clang-tidy", "clang-tidy", {R.LINTER}, "clang-tidy"),
    tool("clangd", "clangd", {R.LANGUAGE_SERVER}, "clangd"),
    tool("gdb", "GDB", {R.DEBUGGER}, "gdb"),
    tool("lldb", "LLDB", {R.DEBUGGER}, "lldb"),
    tool("make", "GNU Make", {R.BUILD}, "make"),
    tool("cmake", "CMake", {R.BUILD}, "cmake"),
    tool("ctest", "CTest", {R.TEST_RUNNER}, "ctest"),
)

_ROLES = frozenset({R.COMPILER, R.BUILD, R.LINTER, R.FORMATTER, R.DEBUGGER, R.TEST_RUNNER})

LANGUAGES: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        id="c",
        name="C",
        tier=Tier.B,
        extensions=(".c", ".h"),
        filenames=("Makefile", "CMakeLists.txt"),
        tools=(
            "gcc",
            "clang",
            "msvc",
            "clang-format",
            "clang-tidy",
            "clangd",
            "gdb",
            "lldb",
            "make",
            "cmake",
            "ctest",
        ),
        essential_roles=frozenset({R.COMPILER}),
        expected_roles=_ROLES,
        tree_sitter="c",
        description="Sistemas, memoria, hardware, bajo nivel",
    ),
    LanguageSpec(
        id="cpp",
        name="C++",
        tier=Tier.B,
        extensions=(".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".h"),
        filenames=("CMakeLists.txt",),
        tools=(
            "g++",
            "clang++",
            "msvc",
            "clang-format",
            "clang-tidy",
            "clangd",
            "gdb",
            "lldb",
            "make",
            "cmake",
            "ctest",
        ),
        essential_roles=frozenset({R.COMPILER}),
        expected_roles=_ROLES,
        tree_sitter="cpp",
        description="Alto rendimiento, motores gráficos, computación científica",
    ),
)
