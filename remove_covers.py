"""
remove_covers.py
================
Lê um arquivo de manifest (ex: catalog_manifest.txt) e remove todas as URLs
de capas, mantendo apenas o caminho dos arquivos (o que vem antes do '|').

Uso:
    python remove_covers.py --input catalog_manifest.txt --output catalog_manifest_limpo.txt
"""

import argparse
import os

def remove_covers(input_path, output_path):
    if not os.path.exists(input_path):
        print(f"Erro: Arquivo de entrada '{input_path}' nao encontrado.")
        return

    clean_lines = []
    total_lines = 0

    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            total_lines += 1
            
            # Pega apenas a parte antes do '|'
            path_only = line.split('|')[0].strip()
            clean_lines.append(path_only)

    with open(output_path, 'w', encoding='utf-8') as f:
        for line in clean_lines:
            f.write(line + '\n')

    print(f"Limpeza concluída!")
    print(f"Total de linhas processadas: {total_lines}")
    print(f"Resultado salvo em: {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Remove URLs de capas de um manifest.')
    parser.add_argument('--input', default='catalog_manifest_ps2.txt', help='Arquivo manifest de entrada')
    parser.add_argument('--output', default='catalog_manifest_limpo.txt', help='Arquivo de saida (sem capas)')
    
    args = parser.parse_args()
    
    remove_covers(args.input, args.output)
