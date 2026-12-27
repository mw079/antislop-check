; null: None
; empty: (Vec|String)::new\(\)|Ok\(\(\)\)|\(\)
; print: e?print(ln)?!
; raise: panic!
; unfinished: (todo|unimplemented)!
; exact: assert_eq!
; mock: \bMock\w+::(new|default)\(
; skipped: #\[ignore\b
; debug: (let .*= *)?dbg!\(.*\);?
; plumbing: ^panic!
; wrap: fn f()
; declare: fn|let|const|use
; implied: should_panic

[(line_comment) (block_comment)] @comment
(function_item name: (identifier) @function.name body: (block) @function.body) @function
(mod_item name: (identifier) @scope.name body: (declaration_list) @scope.body) @scope
((attribute_item) @_a . (mod_item) @in_tests (#eq? @_a "#[cfg(test)]"))
((attribute_item) @test.mark . (attribute_item)* . (function_item name: (identifier) @test.name body: (block) @test.body) @test (#match? @test.mark "^#\\[(\\w+::)*(test|rstest|test_case)\\b"))
((macro_invocation macro: (_) @_m) @assert (#match? @_m "^((\\w+::)*(\\w+_)?assert|panic|\\w+_snapshot$)"))
((call_expression function: (_) @_f) @assert (#match? @_f "^(\\w+::)*(assert|check|expect|verify)_\\w+$"))
((if_expression condition: (let_condition pattern: (tuple_struct_pattern type: (identifier) @_e) value: (_) @handler.tried) consequence: (block) @handler.body) @handler (#eq? @_e "Err"))
((match_expression value: (_) @handler.tried body: (match_block (match_arm pattern: (match_pattern (tuple_struct_pattern) @_p !condition) value: [(block) (unit_expression) (macro_invocation)] @handler.body) @handler)) (#match? @_p "^Err\\((ref |mut )*[a-z_]\\w*\\)$"))
((use_declaration argument: (_) @import) (#match? @import "^\\w+::"))
([(attribute_item) (inner_attribute_item)] @silenced (#match? @silenced "allow\\((warnings|clippy::all)\\)"))
(function_item (visibility_modifier) name: (_) @reachable)
[(impl_item trait: (_) body: (_ (function_item name: (_) @reachable))) (trait_item body: (_ (function_item name: (_) @reachable)))]
((attribute_item) . (function_item name: (_) @reachable))
((function_item name: (_) @reachable) (#eq? @reachable "main"))
(block (expression_statement [(return_expression) (break_expression) (continue_expression)]) . (_) @unreachable)
