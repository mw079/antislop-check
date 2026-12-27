; statement: .*\$[\w{(].*
; print: echo|printf
; raise: echo
; exact: ^\[.* (=|-eq) |assert_equal\b
; setup: setup_(file|suite)\b
; debug: set -x
; declare: local
; implied: \w

(comment) @comment
((function_definition name: (_) @function.name body: (_) @function.body) @function (#not-match? @function.name "^test_"))
((function_definition name: (_) @test.name body: (_) @test.body) @test (#match? @test.name "^test_"))
[(test_command) @assert ((command name: (_) @_f) @assert (#match? @_f "^(assert|refute|fail$)"))]
((comment) @silenced (#match? @silenced "shellcheck disable=all"))
(_ (command name: (_) @_r) . [(command) (if_statement) (declaration_command) (variable_assignment)] @unreachable (#any-of? @_r "return" "exit" "break" "continue") (#not-eq? @unreachable "}"))
