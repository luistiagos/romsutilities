import os
import csv
import shutil

def sync_sms_metadata():
    manifest_path = r'e:\fetchimagers\catalog_manifest.txt'
    manifest_sms_path = r'e:\fetchimagers\catalog_manifest_sms2.txt'
    info_path = r'e:\fetchimagers\info_from_hfsplay.csv'
    info_sms_path = r'e:\fetchimagers\infosms.csv'

    # Backup files
    print("Criando backups...")
    if os.path.exists(manifest_path):
        shutil.copy(manifest_path, manifest_path + '.bak')
    if os.path.exists(info_path):
        shutil.copy(info_path, info_path + '.bak')

    # 1. Update catalog_manifest.txt
    print("Atualizando catalog_manifest.txt...")
    if os.path.exists(manifest_path):
        with open(manifest_path, 'r', encoding='utf-8', errors='ignore') as f:
            manifest_lines = f.readlines()
    else:
        manifest_lines = []

    # Filter out old sms entries
    new_manifest_lines = [line for line in manifest_lines if not line.strip().startswith('sms/')]
    
    # Read new sms entries
    if os.path.exists(manifest_sms_path):
        with open(manifest_sms_path, 'r', encoding='utf-8', errors='ignore') as f:
            new_sms_lines = f.readlines()
    else:
        print(f"Erro: {manifest_sms_path} não encontrado.")
        return
    
    # Add new entries (ensuring they have a newline if needed)
    added_count = 0
    for line in new_sms_lines:
        if line.strip():
            if not line.endswith('\n'):
                line += '\n'
            new_manifest_lines.append(line)
            added_count += 1

    with open(manifest_path, 'w', encoding='utf-8') as f:
        f.writelines(new_manifest_lines)
    print(f"Manifest atualizado. {added_count} novas entradas de SMS adicionadas.")

    # 2. Update info_from_hfsplay.csv
    print("Atualizando info_from_hfsplay.csv...")
    
    if not os.path.exists(info_path):
        print(f"Erro: {info_path} não encontrado.")
        return

    # Read main CSV
    main_rows = []
    header = None
    with open(info_path, 'r', encoding='utf-8-sig', errors='ignore') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        for row in reader:
            if row.get('mnemonico') != 'sms':
                main_rows.append(row)

    # Read SMS CSV
    new_sms_rows = []
    if os.path.exists(info_sms_path):
        with open(info_sms_path, 'r', encoding='utf-8-sig', errors='ignore') as f:
            reader = csv.DictReader(f)
            for row in reader:
                new_sms_rows.append(row)
    else:
        print(f"Aviso: {info_sms_path} não encontrado. Nenhuma linha de info SMS será adicionada.")

    # Combine
    all_rows = main_rows + new_sms_rows

    with open(info_path, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(all_rows)
    
    print(f"CSV atualizado. {len(new_sms_rows)} registros de SMS adicionados/substituídos.")

if __name__ == "__main__":
    sync_sms_metadata()
