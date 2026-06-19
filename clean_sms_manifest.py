import os

input_path = 'catalog_manifest_sms.txt'
output_path = 'catalog_manifest_sms2.txt'

if os.path.exists(input_path):
    size = os.path.getsize(input_path)
    print(f"DEBUG: O arquivo {input_path} existe e tem {size} bytes.")
    
    if size == 0:
        print(f"ERRO: O arquivo {input_path} está vazio no disco. Salve o arquivo no editor (Ctrl+S) e tente novamente.")
        exit(1)

    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except UnicodeDecodeError:
        print("DEBUG: Falha ao ler como UTF-8, tentando utf-16...")
        with open(input_path, 'r', encoding='utf-16') as f:
            lines = f.readlines()
    
    clean_lines = []
    for line in lines:
        line = line.strip()
        if line:
            clean_lines.append(line.split('|')[0].strip())
            
    with open(output_path, 'w', encoding='utf-8') as f:
        for line in clean_lines:
            f.write(line + '\n')
    print(f"Limpeza de {input_path} concluída. {len(clean_lines)} linhas processadas.")
else:
    print(f"Arquivo {input_path} não encontrado.")
