Valgrind 输出：会提示Mismatched free() / delete / delete[]（释放方式不匹配）。
Valgrind 常用参数说明
--leak-check=full：详细显示内存泄漏信息
--show-leak-kinds=all：显示所有类型的泄漏（definitely lost、indirectly lost 等）
--track-origins=yes：跟踪未初始化内存的来源
-g：编译时加调试信息，Valgrind 可显示具体行号
