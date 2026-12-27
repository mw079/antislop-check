; debug: dump\(\w+\)
; caught: error
; null: nil
; print: print|debugPrint|NSLog
; raise: fatalError|preconditionFailure
; skipped: \.disabled\(
; skip: (throw |try )?XCTSkip\w*
; plumbing: NotNil\(
; wrap: func f()
; declare: let|var|func
; anything: (:|->) *(any )?Any(Object)?\b

[(comment) (multiline_comment)] @comment
(function_declaration name: (simple_identifier) @function.name body: (function_body) @function.body) @function
(class_declaration name: (_) @scope.name body: (_) @scope.body) @scope
((function_declaration name: (simple_identifier) @test.name body: (function_body) @test.body) @test (#match? @test.name "^test"))
((function_declaration (modifiers) @_m name: (simple_identifier) @test.name body: (function_body) @test.body) @test (#match? @_m "@Test\\b"))
((call_expression . (_) @_f) @assert (#match? @_f "^XCT(Assert|Unwrap|Fail)"))
((macro_invocation (simple_identifier) @_f) @assert (#any-of? @_f "expect" "require"))
(do_statement (statements) @handler.tried (catch_block !error (statements)? @handler.body) @handler)
(do_statement (statements) @handler.tried (catch_block error: (pattern (value_binding_pattern)) (statements)? @handler.body) @handler)
((comment) @silenced (#match? @silenced "swiftlint:disable all"))
((function_declaration name: (_) @reachable) @_d (#not-match? @_d "^[^(]*\\b(private|fileprivate)\\b"))
((function_declaration (modifiers) @_m name: (_) @reachable) (#match? @_m "@|override"))
(statements (control_transfer_statement) . (_) @unreachable)
