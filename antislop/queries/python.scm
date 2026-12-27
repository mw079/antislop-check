; null: None
; empty: True|False
; noop: pass|\.\.\.
; print: print
; unfinished: raise NotImplementedError\b
; mock: ((?<![\w.])|\bmock(er)?\.)patch(\.(object|multiple))?\((?!["'][\w.]*\.[A-Z][A-Z0-9_]+["'])|\b(Magic|Async)?Mock\(
; mock: \bmonkeypatch\.setattr\((?![^)]*["'.][A-Z][A-Z0-9_]+["'])
; skipped: @pytest\.mark\.(skip|xfail)\b|\.skipif\((True|1)\b|@(unittest\.)?skipIf\(True|@(unittest\.)?(skip\b|expectedFailure)
; skip: pytest\.skip|self\.skipTest|raise (unittest\.)?SkipTest
; skips_all: pytestmark *=.*\bmark\.(skip|xfail)\b|pytest\.skip\(.*allow_module_level|raise (unittest\.)?SkipTest
; helper: (return|yield)\s+\S
; setup: def setup_\w+|@pytest\.fixture\(.*autouse=True
; suppress: type: *ignore(?!\[)|noqa(?! *:)\b
; debug: breakpoint\(\)|import i?pdb\b.*|i?pdb\.set_trace\(\)|print\(f"\{\w+=\}"\)|pprint\([a-z_]\w*\)
; plumbing: \bis not None$
; declare: def|from
; vague: (?:Base)?Exception
; assigns: assignment
; anything: (?<=: )(Any|object)\b|-> (Any|object)\b

(comment) @comment
(function_definition name: (identifier) @function.name body: (block) @function.body) @function
(class_definition name: (identifier) @scope.name body: (block) @scope.body) @scope
(decorated_definition definition: (class_definition name: (identifier) @scope.name body: (block) @scope.body)) @scope
((function_definition name: (identifier) @test.name body: (block) @test.body) @test (#match? @test.name "^test"))
((decorated_definition definition: (function_definition name: (identifier) @test.name body: (block) @test.body)) @test (#match? @test.name "^test"))
(assert_statement) @assert
((call function: [(identifier) @_m (attribute attribute: (identifier) @_m)]) @assert (#match? @_m "^(assert|raises|expect)"))
(try_statement body: (_) @handler.tried (except_clause . (block) @handler.body) @handler)
(try_statement body: (_) @handler.tried (except_clause value: [(identifier) @_e (tuple (identifier) @_e) (as_pattern [(identifier) @_e (tuple (identifier) @_e)])] (block) @handler.body) @handler (#match? @_e "^(Base)?Exception$"))
((with_statement (with_clause . (with_item value: (call function: (_) @_f arguments: (argument_list (identifier) @_e))) .) body: (_) @handler.tried) @handler (#match? @_f "^(contextlib\\.)?suppress$") (#match? @_e "^(Base)?Exception$"))
(import_statement name: [(dotted_name) @import (aliased_import (dotted_name) @import)])
(import_from_statement module_name: (dotted_name) @import)
(decorated_definition definition: (function_definition name: (identifier) @reachable))
(class_definition superclasses: (argument_list (_)) body: (block (function_definition name: (identifier) @reachable)))
((function_definition name: (identifier) @reachable) (#match? @reachable "^(__\\w+__|main)$"))
(import_statement name: [(dotted_name . (identifier) @imported) (aliased_import alias: (identifier) @imported)])
(import_from_statement name: (dotted_name (identifier) @imported))
(import_from_statement name: (aliased_import name: (_) @_n alias: (identifier) @imported) (#not-eq? @_n @imported))
((block [(return_statement) (raise_statement) (continue_statement) (break_statement)] . (_) @unreachable) (#not-match? @unreachable "^(#|yield)"))
(import_from_statement module_name: (relative_import (dotted_name)) @file)
