$base = '\\100.114.154.50\NexusTrader'
foreach ($rel in @('services\nexus_data\mt5_connector.py', 'services\nexus_data\main.py')) {
    $f = "$base\$rel"
    python -c "import ast,sys; ast.parse(open(sys.argv[1],encoding='utf-8').read()); print('SYNTAX OK: ' + sys.argv[1])" $f
}
