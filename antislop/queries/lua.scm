; debug: print\(vim\.inspect\(.*\)\)|debug\.debug\(\)
; null: nil
; print: print
; raise: error
; exact: \bsame\(|\beq[ (]
; mock: \bstub\(
; setup: before_each\b
; suppress: luacheck: *ignore$
; wait: wait
; declare: local|function

(comment) @comment
(function_declaration name: [(identifier) @function.name (_ field: (_) @function.name) (_ method: (_) @function.name)] body: (_) @function.body) @function
(assignment_statement (variable_list name: [(identifier) @function.name (_ field: (_) @function.name)]) (expression_list value: (function_definition body: (_) @function.body))) @function
((function_call name: (identifier) @_f arguments: (arguments . (string) @scope.name (function_definition body: (_) @scope.body))) @scope (#eq? @_f "describe"))
((function_call name: (identifier) @scope.name arguments: (arguments . (function_definition body: (_) @scope.body))) @scope (#eq? @scope.name "before_each"))
((function_call name: (identifier) @_f arguments: (arguments . (string) @test.name (function_definition body: (_) @test.body))) @test (#any-of? @_f "it" "test"))
((function_declaration name: (_) @test.name body: (_) @test.body) @test (#match? @test.name "(^|[.:])test[A-Z_]"))
((function_call name: (_) @_f) @assert (#match? @_f "^((assert|luaunit|lu)\\b|eq$|MiniTest\\.expect)"))
((block (function_call name: (identifier) @_f arguments: (_) @handler.tried) @handler) (#any-of? @_f "pcall" "xpcall"))
((variable_declaration (assignment_statement (variable_list . name: (identifier) @imported .) (expression_list value: (function_call name: (identifier) @_f)))) (#eq? @_f "require"))
(function_declaration name: (_ (_) @reachable))
(block (break_statement) . (_) @unreachable)
(assignment_statement (variable_list name: (_ field: (_) @reachable)))
