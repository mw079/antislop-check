; null: null
; print: print(ln)?|System\.(out|err)\.\w+|\w+\.printStackTrace
; unfinished: TODO\(
; exact: assertSame|\bshouldBe\b
; module_mock: @Mock(ito)?Bean\b
; mock: \bmockk[<(]|\bmock(Static|Construction)\(
; skipped: @(Disabled|Ignore)\b
; setup: @Before(Each|All|Class)?\b
; suppress: ktlint-disable$
; plumbing: NotNull\(
; wait: delay
; declare: fun|val|var
; vague: Exception|Throwable
; wraps: throw
; anything: : *Any\b

[(line_comment) (multiline_comment)] @comment
(function_declaration (simple_identifier) @function.name (function_body) @function.body) @function
[(class_declaration (type_identifier) @scope.name (class_body) @scope.body) (object_declaration (type_identifier) @scope.name (class_body) @scope.body)] @scope
((function_declaration (modifiers) @_m (simple_identifier) @test.name (function_body) @test.body) @test (#match? @_m "@(?!After|Before)\\w*Test\\b"))
((call_expression (simple_identifier) @_f (call_suffix (value_arguments . (value_argument (string_literal) @test.name)) (annotated_lambda (lambda_literal (statements) @test.body)))) @test (#any-of? @_f "test" "it" "should" "scenario"))
((call_expression . (_) @_f) @assert (#match? @_f "^(Assert\\w*\\.)?(assert|verify|fail|should)|\\.(should|isEqualTo|isTrue|isFalse|isNull)"))
((infix_expression (_) (simple_identifier) @_f) @assert (#match? @_f "^should"))
((try_expression (statements) @handler.tried (catch_block (user_type) @_t (statements) @handler.body) @handler) (#match? @_t "^(Exception|Throwable)$"))
((try_expression (statements) @handler.tried (catch_block (user_type) @_t .) @handler) (#match? @_t "^(Exception|Throwable)$"))
((import_header (identifier (simple_identifier) @imported .) .) (#not-match? @imported "^(get|set|getValue|setValue|provideDelegate|invoke|iterator|contains|compareTo|plus|minus|times|div|rem|not|inc|dec|rangeTo|unaryMinus|component\\d|\\w+Assign)$"))
(import_header (import_alias (type_identifier) @imported))
((annotation) @silenced (#match? @silenced "^@(file:)?Suppress\\(\"(ALL|all)\"\\)"))
((function_declaration (simple_identifier) @reachable) @_d (#not-match? @_d "^[^(]*\\b(private|internal)\\b"))
((function_declaration (modifiers) @_m (simple_identifier) @reachable) (#match? @_m "@|override"))
(statements (jump_expression) . (_) @unreachable)
