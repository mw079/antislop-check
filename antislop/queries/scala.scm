; null: null|None
; empty: \(\)
; print: print(ln)?|System\.(out|err)\.\w+|\w+\.printStackTrace
; unfinished: \?\?\?$
; exact: assertSame|\bshouldBe\b
; skip: cancel(?=\(")|pending$
; skipped: @(Disabled|Ignore)\b|^ignore\(
; setup: @Before(Each|All|Class)?\b
; plumbing: NotNull\(
; declare: def|val|var
; vague: Exception|Throwable
; wraps: throw
; anything: : *Any\b

[(comment) (block_comment)] @comment
(function_definition name: (_) @function.name body: (_) @function.body) @function
[(class_definition name: (_) @scope.name body: (_) @scope.body) (object_definition name: (_) @scope.name body: (_) @scope.body) (trait_definition name: (_) @scope.name body: (_) @scope.body)] @scope
((function_definition (annotation) @_a name: (_) @test.name body: (_) @test.body) @test (#match? @_a "^@\\w*Test\\b"))
((call_expression function: (call_expression function: (identifier) @_f arguments: (arguments . (_) @test.name)) arguments: (block) @test.body) @test (#any-of? @_f "test" "it" "ignore" "property"))
((infix_expression left: (_) @test.name operator: (_) @_o right: (_) @test.body) @test (#eq? @_o "in") (#not-match? @test.name "^\\w+$"))
((infix_expression left: (_) @scope.name operator: (_) @_o right: (block) @scope.body) @scope (#any-of? @_o "should" "must" "when" "can"))
((call_expression function: (call_expression function: (identifier) @_f arguments: (arguments . (_) @scope.name)) arguments: (block) @scope.body) @scope (#any-of? @_f "describe" "suite"))
((call_expression function: (_) @_f) @assert (#match? @_f "^(assert|fail$|verify|intercept)|\\.(must|should)$"))
((infix_expression operator: (_) @_o right: (_) @_r) @assert (#match? @_o "^(should|must|===$)") (#not-match? @_r "^\\{"))
((try_expression body: (_) @handler.tried (catch_clause (case_block (case_clause pattern: (_) @_p) @handler @handler.body))) (#match? @_p "^(\\w+|\\w+: *(Exception|Throwable)|NonFatal\\(\\w+\\))$"))
((import_declaration (identifier) @imported .) (#match? @imported "^[A-Z]") (#not-match? @imported "(Int|Long|Double|Ops|Syntax)$"))
((import_declaration (namespace_selectors (identifier) @imported)) (#match? @imported "^[A-Z]") (#not-match? @imported "(Int|Long|Double|Ops|Syntax)$"))
(import_declaration (namespace_selectors [(arrow_renamed_identifier alias: (identifier) @imported) (as_renamed_identifier alias: (identifier) @imported)]))
((annotation !arguments) @silenced (#eq? @silenced "@nowarn"))
((function_definition name: (_) @reachable) @_d (#not-match? @_d "^[^(]*\\bprivate\\b"))
((function_definition name: (_) @reachable) @_d (#match? @_d "^(@|[^(={]*\\b(override|implicit)\\b)"))
(block [(return_expression) (throw_expression)] . (_) @unreachable)
