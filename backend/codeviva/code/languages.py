"""What each language calls things in its syntax tree.

tree-sitter gives every language its own node names: a call is `call` in Python,
`call_expression` in JavaScript and `method_invocation` in Java. The tables here
translate them, so that the rest of the code can ask for "calls" or "loops"
without knowing which language it is looking at.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property

import tree_sitter_c_sharp
import tree_sitter_cpp
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_php
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Parser


def _names(text: str) -> frozenset[str]:
    return frozenset(text.split())


@dataclass(frozen=True)
class Lang:
    key: str
    label: str
    extensions: tuple[str, ...]
    grammar: Callable[[], object]
    functions: frozenset[str]
    classes: frozenset[str]
    calls: frozenset[str]
    loops: frozenset[str]
    ifs: frozenset[str]
    branches: frozenset[str]  # other places where the code can go two ways
    catches: frozenset[str]
    exits: frozenset[str]  # statements that leave the block they are in
    strings: frozenset[str]
    numbers: frozenset[str]
    comments: frozenset[str] = field(default_factory=lambda: _names("comment"))
    family: str = ""  # languages that can call each other

    def __post_init__(self) -> None:
        if not self.family:
            object.__setattr__(self, "family", self.key)

    @cached_property
    def parser(self) -> Parser:
        return Parser(Language(self.grammar()))


_JS = dict(
    functions=_names(
        "function_declaration generator_function_declaration method_definition "
        "arrow_function function_expression generator_function"
    ),
    classes=_names("class_declaration abstract_class_declaration class"),
    calls=_names("call_expression new_expression jsx_opening_element jsx_self_closing_element"),
    loops=_names("for_statement for_in_statement while_statement do_statement"),
    ifs=_names("if_statement"),
    branches=_names("ternary_expression switch_case"),
    catches=_names("catch_clause"),
    exits=_names("return_statement throw_statement break_statement continue_statement"),
    strings=_names("string template_string"),
    numbers=_names("number"),
    family="javascript",
)

LANGUAGES: tuple[Lang, ...] = (
    Lang(
        key="python",
        label="Python",
        extensions=(".py", ".ipynb"),
        grammar=tree_sitter_python.language,
        functions=_names("function_definition"),
        classes=_names("class_definition"),
        calls=_names("call"),
        loops=_names("for_statement while_statement"),
        ifs=_names("if_statement"),
        branches=_names("elif_clause conditional_expression case_clause"),
        catches=_names("except_clause except_group_clause"),
        exits=_names("return_statement raise_statement break_statement continue_statement"),
        strings=_names("string"),
        numbers=_names("integer float"),
    ),
    Lang(
        key="javascript",
        label="JavaScript",
        extensions=(".js", ".jsx", ".mjs", ".cjs"),
        grammar=tree_sitter_javascript.language,
        **_JS,
    ),
    Lang(
        key="typescript",
        label="TypeScript",
        extensions=(".ts", ".mts", ".cts"),
        grammar=tree_sitter_typescript.language_typescript,
        **_JS,
    ),
    Lang(
        key="tsx",
        label="TypeScript",
        extensions=(".tsx",),
        grammar=tree_sitter_typescript.language_tsx,
        **_JS,
    ),
    Lang(
        key="java",
        label="Java",
        extensions=(".java",),
        grammar=tree_sitter_java.language,
        functions=_names("method_declaration constructor_declaration"),
        classes=_names("class_declaration interface_declaration enum_declaration record_declaration"),
        calls=_names("method_invocation object_creation_expression"),
        loops=_names("for_statement enhanced_for_statement while_statement do_statement"),
        ifs=_names("if_statement"),
        branches=_names("ternary_expression switch_block_statement_group switch_rule"),
        catches=_names("catch_clause"),
        exits=_names("return_statement throw_statement break_statement continue_statement"),
        strings=_names("string_literal"),
        numbers=_names("decimal_integer_literal decimal_floating_point_literal hex_integer_literal"),
        comments=_names("line_comment block_comment"),
    ),
    Lang(
        key="csharp",
        label="C#",
        extensions=(".cs",),
        grammar=tree_sitter_c_sharp.language,
        functions=_names("method_declaration constructor_declaration local_function_statement"),
        classes=_names("class_declaration interface_declaration struct_declaration record_declaration"),
        calls=_names("invocation_expression object_creation_expression"),
        loops=_names("for_statement foreach_statement while_statement do_statement"),
        ifs=_names("if_statement"),
        branches=_names("conditional_expression switch_section switch_expression_arm"),
        catches=_names("catch_clause"),
        exits=_names("return_statement throw_statement break_statement continue_statement"),
        strings=_names(
            "string_literal verbatim_string_literal raw_string_literal interpolated_string_expression"
        ),
        numbers=_names("integer_literal real_literal"),
    ),
    Lang(
        key="cpp",
        label="C++",
        extensions=(".cpp", ".cc", ".cxx", ".hpp", ".hh", ".h", ".c", ".ino"),
        grammar=tree_sitter_cpp.language,
        functions=_names("function_definition"),
        classes=_names("class_specifier struct_specifier"),
        calls=_names("call_expression"),
        loops=_names("for_statement for_range_loop while_statement do_statement"),
        ifs=_names("if_statement"),
        branches=_names("conditional_expression case_statement"),
        catches=_names("catch_clause"),
        exits=_names("return_statement throw_statement break_statement continue_statement"),
        strings=_names("string_literal raw_string_literal"),
        numbers=_names("number_literal"),
    ),
    Lang(
        key="php",
        label="PHP",
        extensions=(".php",),
        grammar=tree_sitter_php.language_php,
        functions=_names("function_definition method_declaration"),
        classes=_names("class_declaration interface_declaration trait_declaration"),
        calls=_names(
            "function_call_expression member_call_expression scoped_call_expression "
            "nullsafe_member_call_expression object_creation_expression"
        ),
        loops=_names("for_statement foreach_statement while_statement do_statement"),
        ifs=_names("if_statement"),
        branches=_names("else_if_clause conditional_expression case_statement"),
        catches=_names("catch_clause"),
        exits=_names("return_statement throw_expression break_statement continue_statement exit_statement"),
        strings=_names("string encapsed_string heredoc"),
        numbers=_names("integer float"),
    ),
)

BY_EXTENSION: dict[str, Lang] = {extension: lang for lang in LANGUAGES for extension in lang.extensions}
BY_KEY: dict[str, Lang] = {lang.key: lang for lang in LANGUAGES}
