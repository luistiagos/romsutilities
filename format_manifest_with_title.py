import csv
import os

def format_manifest():
    manifest_path = r'e:\fetchimagers\catalog_manifest.txt'
    csv_path = r'e:\fetchimagers\info_from_hfsplay.csv'
    
    # 1. Load the CSV into a dictionary
    print("Loading CSV...")
    game_titles = {}
    if os.path.exists(csv_path):
        with open(csv_path, 'r', encoding='utf-8-sig', errors='ignore') as f:
            reader = csv.DictReader(f)
            for row in reader:
                sys = row.get('mnemonico', '').strip()
                path = row.get('path', '').strip()
                name = row.get('name', '').strip()
                if sys and path:
                    key = f"{sys}/{path}"
                    game_titles[key] = name

    # 2. Process the manifest
    print("Processing manifest...")
    if not os.path.exists(manifest_path):
        print(f"Error: {manifest_path} not found.")
        return

    with open(manifest_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    new_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            new_lines.append("\n")
            continue
        
        parts = line.split('|')
        file_path = parts[0].strip()
        
        # Determine the image url (if present)
        img_url = parts[1].strip() if len(parts) > 1 else ""
        
        # If the line already has 3 parts (path, title, url), maybe it was already formatted.
        if len(parts) >= 3:
            new_lines.append(line + "\n")
            continue
        
        # Get title from dictionary
        title = game_titles.get(file_path, "")
        
        # Clean up accidental extensions in the title from the CSV
        if title:
            for ext in ['.a26', '.sms', '.gg', '.a78', '.lnx', '.ws', '.wsc', '.pce', '.ngp', '.ngc', '.chd', '.iso', '.bin', '.cue', '.img', '.mdf', '.sfc', '.smc', '.nes', '.gba', '.gbc', '.gb', '.n64', '.z64', '.v64', '.md', '.gen', '.smd', '.pbp', '.cso', '.nds', '.3ds', '.cia', '.gcm', '.wbfs', '.wad', '.rom']:
                if title.lower().endswith(ext):
                    title = title[:-len(ext)].strip()
                    break

        # Fallback to a cleaner filename if not found in CSV
        if not title:
            if '/' in file_path:
                filename = file_path.split('/', 1)[1]
            else:
                filename = file_path
                
            # Remove extension
            title = filename.rsplit('.', 1)[0]
            
            # Optionally remove some common brackets like (USA)
            # import re
            # title = re.sub(r'\(.*?\)', '', title).strip()
            # title = re.sub(r'\[.*?\]', '', title).strip()

        # Format: path|title|url
        new_line = f"{file_path}|{title}|{img_url}\n"
        new_lines.append(new_line)

    # Backup the original manifest just in case
    import shutil
    shutil.copy(manifest_path, manifest_path + '.bak_format')

    # Write the new manifest
    with open(manifest_path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    
    print("Manifest formatted successfully.")

if __name__ == "__main__":
    format_manifest()
