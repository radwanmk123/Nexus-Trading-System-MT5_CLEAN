$base = '\\100.114.154.50\NexusTrader'
python -c "import ast,sys; ast.parse(open(sys.argv[1],encoding='utf-8').read()); print('SYNTAX OK')" "$base\services\nexus_data\main.py"
