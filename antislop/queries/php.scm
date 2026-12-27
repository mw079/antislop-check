; null: null
; print: echo|print|var_dump|error_log|printf
; exact: assertSame
; mock: \bcreateMock\(|getMockBuilder\(|shouldReceive\(
; skip: (\$this->|self::)markTest(Skipped|Incomplete)\b
; skipped: \)->(skip|todo)\(
; suppress: @phpstan-ignore-(?:next-)?line|@psalm-suppress all\b|phpcs:ignore$
; debug: (die\()?(dd|dump|var_dump|ray)\(.*\);?|print_r\(\$\w+\);?
; plumbing: NotNull\(
; declare: use|function
; implied: @?expectedException
; vague: \\?Exception|\\?Throwable
; assigns: assignment_expression
; wraps: throw
; anything: \bmixed\b

(comment) @comment
[(method_declaration name: (name) @function.name body: (_) @function.body) (function_definition name: (name) @function.name body: (_) @function.body)] @function
[(class_declaration name: (name) @scope.name body: (_) @scope.body) (trait_declaration name: (name) @scope.name body: (_) @scope.body)] @scope
((method_declaration name: (name) @test.name body: (_) @test.body) @test (#match? @test.name "^test"))
((method_declaration (attribute_list) @_a name: (name) @test.name body: (_) @test.body) @test (#match? @_a "\\bTest\\b"))
((comment) @_c . (method_declaration name: (name) @test.name body: (_) @test.body) @test (#match? @_c "@test\\b"))
((function_call_expression function: (name) @_f arguments: (arguments . (_) @test.name (argument [(anonymous_function body: (_) @test.body) (arrow_function body: (_) @test.body)]))) @test (#match? @_f "^(it|test)$"))
([(member_call_expression name: (name) @_n) (scoped_call_expression name: (name) @_n)] @assert (#match? @_n "^(assert|to[A-Z]|fail$|expectException)"))
((try_statement body: (_) @handler.tried (catch_clause type: (_) @_t body: (_) @handler.body) @handler) (#match? @_t "(^|\\| *)\\\\?(Exception|Throwable)( *\\||$)"))
(namespace_use_clause [(name) @imported (qualified_name (name) @imported)] !alias)
(namespace_use_clause alias: (name) @imported)
((method_declaration name: (_) @reachable) @_d (#not-match? @_d "^[^{(]*\\bprivate\\b"))
[(method_declaration (attribute_list) name: (_) @reachable) (function_definition (attribute_list) name: (_) @reachable)]
((method_declaration name: (_) @reachable) (#match? @reachable "^__"))
(compound_statement [(return_statement) (break_statement) (continue_statement) (expression_statement (throw_expression))] . [(expression_statement) (if_statement) (foreach_statement) (return_statement)] @unreachable)
([(require_once_expression (binary_expression left: (name) @_d right: [(string (string_content) @file) (encapsed_string (string_content) @file)])) (require_expression (binary_expression left: (name) @_d right: [(string (string_content) @file) (encapsed_string (string_content) @file)]))] (#eq? @_d "__DIR__"))
