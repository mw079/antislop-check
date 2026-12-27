; null: nil
; noop: next
; print: puts|print|pp?|warn
; raise: raise|fail
; unfinished: raise NotImplementedError\b
; exact: assert_equal\b|\beq[ (]
; mock: \ballow(_any_instance_of)?\(|\b(instance_)?double\(|\.stubs?[ (]
; skipped: , *(:(skip|pending)\b|(skip|pending): *[\w"'])|^x(it|test|describe|context|specify)\b
; suppress: rubocop:disable all\b
; debug: binding\.(pry|irb|break)|byebug|debugger|pp? \w+
; declare: def|require
; vague: Exception
; assigns: assignment

(comment) @comment
[(method name: (_) @function.name body: (_) @function.body) (singleton_method name: (_) @function.name body: (_) @function.body)] @function
[(class name: (_) @scope.name body: (_) @scope.body) (module name: (_) @scope.name body: (_) @scope.body)] @scope
((call method: (identifier) @_m arguments: (argument_list . (_) @scope.name) block: (do_block body: (_) @scope.body)) @scope (#match? @_m "^x?(describe|context)$"))
((call method: (identifier) @scope.name block: (do_block body: (_) @scope.body)) @scope (#eq? @scope.name "before"))
((method name: (identifier) @test.name body: (_) @test.body) @test (#match? @test.name "^test_"))
((call method: (identifier) @_m arguments: (argument_list . (_) @test.name) block: (_ body: (_) @test.body)) @test (#match? @_m "^x?(it|test|specify|scenario)$"))
((call method: (identifier) @_m !arguments block: (_ body: (_) @test.name @test.body)) @test (#match? @_m "^x?(it|specify)$"))
((call method: (identifier) @_m) @assert (#match? @_m "^((assert|refute|must|wont)(_\\w+)?|expect_\\w+|flunk|to|not_to|to_not)$"))
([(begin (rescue !exceptions body: (then) @handler.body) @handler) (body_statement (rescue !exceptions body: (then) @handler.body) @handler)] @handler.tried)
([(begin (rescue exceptions: (exceptions (_) @_e) body: (then) @handler.body) @handler) (body_statement (rescue exceptions: (exceptions (_) @_e) body: (then) @handler.body) @handler)] @handler.tried (#match? @_e "^(StandardError|Exception)$"))
([(begin (rescue !exceptions !body) @handler) (body_statement (rescue !exceptions !body) @handler)] @handler.tried)
([(begin (rescue exceptions: (exceptions (_) @_e) !body) @handler) (body_statement (rescue exceptions: (exceptions (_) @_e) !body) @handler)] @handler.tried (#match? @_e "^(StandardError|Exception)$"))
(class superclass: (_) body: (body_statement (method name: (_) @reachable)))
((method name: (_) @reachable) (#any-of? @reachable "initialize" "method_missing" "each" "call" "to_s" "to_h" "inspect" "hash" "included" "inherited"))
([(body_statement [(return) (next) (break)] . [(call) (assignment) (if) (return)] @unreachable) (then [(return) (next) (break)] . [(call) (assignment) (if) (return)] @unreachable) (body_statement (call !receiver method: (identifier) @_r) . [(call) (assignment) (if) (return)] @unreachable) (then (call !receiver method: (identifier) @_r) . [(call) (assignment) (if) (return)] @unreachable)] (#any-of? @_r "raise" "fail"))
(rescue_modifier body: (_) @handler.tried handler: (_) @handler.body) @handler
((call method: (identifier) @_m arguments: (argument_list . (string (string_content) @file) .)) (#eq? @_m "require_relative"))
