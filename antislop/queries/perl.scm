; debug: (print|warn)( STDERR)? Dumper\b(?!.* if ).*|\$DB::single *= *1;?
; null: undef
; noop: next
; print: print( STDERR)?|warn|say
; raise: die|croak|confess
; exact: ^is(_deeply)?\b
; mock: \bMock(Module|Object)\b
; skip: plan skip_all
; declare: my|our|use

(comment) @comment
(subroutine_declaration_statement name: (_) @function.name (signature)? @function.parameters body: (_) @function.body) @function
((ambiguous_function_call_expression function: (_) @_f (_) @test.name (anonymous_subroutine_expression body: (_) @test.body)) @test (#eq? @_f "subtest"))
((_ function: (_) @_f arguments: (_ . (_) @test.name (anonymous_subroutine_expression body: (_) @test.body))) @test (#eq? @_f "subtest"))
((_ function: (_) @_f) @assert (#match? @_f "^(ok|is|isnt|like|unlike|is_deeply|cmp_ok|isa_ok|can_ok|pass|fail|throws_ok|lives_ok|dies_ok|eq_or_diff)$"))
((method_call_expression method: (_) @_m) @assert (#match? @_m "_(ok|is|isnt|like|unlike|exists|exists_not)$"))
((expression_statement (eval_expression (block) @handler.tried)) @handler . (_) @_n (#not-match? @_n "\\$(@|EVAL_ERROR)"))
(try_statement try_block: (_) @handler.tried catch_block: (_) @handler.body) @handler
((comment) @silenced (#match? @silenced "## no critic *$"))
((subroutine_declaration_statement name: (_) @reachable) (#not-match? @reachable "^_"))
([(block (expression_statement [(return_expression) (loopex_expression)]) . (_) @unreachable) (block (expression_statement (_ function: (_) @_r)) . (_) @unreachable)] (#any-of? @_r "die" "croak" "confess"))
