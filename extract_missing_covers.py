"""
extract_missing_covers.py
========================
Lê um arquivo de manifest (ex: catalog_manifest_ps2.txt) e extrai apenas as linhas
que NÃO possuem uma URL de capa (sem o caractere '|' ou com URL vazia).

Uso:
    python extract_missing_covers.py --input catalog_manifest.txt --output missing_items.txt
"""

import argparse
import os

def extract_missing(input_path, output_path):
    if not os.path.exists(input_path):
        print(f"Erro: Arquivo de entrada '{input_path}' nao encontrado.")
        return

    missing_lines = []
    total_lines = 0

    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            total_lines += 1
            
            # Verifica se tem o separador '|' e se tem algo depois dele
            if '|' not in line:
                missing_lines.append(line)
            else:
                parts = line.split('|')
                if len(parts) < 2 or not parts[1].strip():
                    missing_lines.append(parts[0])

    with open(output_path, 'w', encoding='utf-8') as f:
        for line in missing_lines:
            f.write(line + '\n')

    print(f"Processamento concluído!")
    print(f"Total de linhas analisadas: {total_lines}")
    print(f"Itens sem capa encontrados: {len(missing_lines)}")
    print(f"Resultado salvo em: {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Extrai itens sem capa de um manifest.')
    parser.add_argument('--input', default='catalog_manifest_ps2.txt', help='Arquivo manifest de entrada')
    parser.add_argument('--output', default='catalog_manifest_sem_capas.txt', help='Arquivo de saida')
    
    args = parser.parse_args()
    
    extract_missing(args.input, args.output)
