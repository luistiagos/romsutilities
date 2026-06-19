import os
import csv
import glob

BAD_COVERS = {
    'https://db.hfsplay.fr/files/2020/04/18/d64a52e5-850c-4c13-8267-6d63a4531bb0_A23dZCh.jpg',
    'https://db.hfsplay.fr/files/2023/09/19/Capture_ArmaWb2.PNG',
    'https://db.hfsplay.fr/files/2019/08/18/Hidden__Dangerous_7xI5HDB.jpg',
    'https://db.hfsplay.fr/files/2019/09/30/4096aee7-8df7-4d21-8468-3c3b1cd0997f_tdWnFoQ.jpg',
    'https://db.hfsplay.fr/files/2019/09/26/7638fafb-6ce9-4ea1-8425-d0d7ffadc426_2C8Mawz.jpg',
    'https://db.hfsplay.fr/files/2019/11/29/SLPS-00498-F-ALL_lgc5QfB.jpg',
    'https://db.hfsplay.fr/files/2019/09/30/22111131-0e77-4b57-a793-e257c4c7343b_oscKl4t.jpg',
    'https://db.hfsplay.fr/files/2019/09/19/9dd6b461-3863-44d6-aa25-7e9893db31d8_DZ4LLec.jpg',
    'https://db.hfsplay.fr/files/2019/11/29/SLPS-01724-F-ALL_DnaEIlf.jpg',
    'https://db.hfsplay.fr/files/2019/11/30/SLPS-03272-F-ALL_R0ycImk.jpg',
    'https://db.hfsplay.fr/files/2019/09/14/1eb0bc71-c01c-4729-8623-20c4856aed46_kxHCdYO.jpg',
    'https://db.hfsplay.fr/files/2019/07/27/Wizkid_v1.0_1449_C2TCqMS.jpg',
    'https://db.hfsplay.fr/files/2019/09/28/64fc50a9-558f-4489-927f-295c5ea95410_urU8wLX.jpg',
    'https://db.hfsplay.fr/files/2019/10/29/b841545b-9594-4aca-912d-8b5152fe5521_6kx5iF7.png',
    'https://db.hfsplay.fr/files/2019/10/07/James_Camerons_Dark_Angel_USA_YEYjehX.png',
    'https://db.hfsplay.fr/files/2019/09/22/96309466-b157-422e-842f-43fcaedbcaf1_XKLstfv.jpg',
    'https://db.hfsplay.fr/files/2019/09/16/95669c49-2baf-4ab6-9ee2-8c74d7dce256_5WrRTEk.jpg',
    'https://db.hfsplay.fr/files/2019/09/03/Mega_lo_Mania_cBY693X.jpg',
    'https://db.hfsplay.fr/files/2019/11/30/SLPS-02189-F-ALL_2tVEcBi.jpg',
    'https://db.hfsplay.fr/files/2019/11/30/SLPM-87259-F-ALL_yjoycI6.jpg',
    'https://db.hfsplay.fr/files/2019/07/24/Driven_USA_nMkkjfT.jpg',
    'https://db.hfsplay.fr/files/2019/09/22/4bb4e6cb-24ee-44dc-893c-5083a2d3063f_ElrpHLm.jpg',
    'https://db.hfsplay.fr/files/2019/09/15/a83e5f3f-f313-47e7-977a-903962227901_SwSqQ8W.jpg',
    'https://db.hfsplay.fr/files/2019/06/14/c2d6a457-ba31-40f6-a6b7-9d0172ce48ba.png',
    'https://db.hfsplay.fr/files/2019/09/23/7672ec9d-3eb0-437b-b347-0563e3d42f32_wb0HSb5.jpg',
    'https://db.hfsplay.fr/files/2019/09/30/1748a1a0-075e-4c63-87ad-60b0af714b4d_e8JecOT.jpg',
    'https://db.hfsplay.fr/files/2019/09/28/cbd61d04-d20e-420f-8e9b-984fe6b1de85_Eh5MecD.jpg',
    'https://db.hfsplay.fr/files/2020/04/18/4318307f-b359-4ce4-bde1-6d0d3cb9c9bb_xFvYDqo.jpg',
    'https://db.hfsplay.fr/files/2019/09/03/Total_Football_Management_SfYaLeH.jpg',
    'https://db.hfsplay.fr/files/2019/09/20/2ea099cc-eaaf-4886-86eb-82501ba9a4c3_Q7ujOJM.jpg',
    'https://db.hfsplay.fr/files/2019/08/29/Tokyo_Xtreme_Racer_-_Drift_2_kbf26I0.png',
    'https://db.hfsplay.fr/files/2019/11/13/Hashire_Hebereke_Japan_AmHu9P8.png',
    'https://db.hfsplay.fr/files/2019/09/24/Mario__Sonic_at_the_Olympic_Games_3QpF7SN.png',
    'https://db.hfsplay.fr/files/2023/09/30/Capture_cGITMj4.PNG',
    'https://db.hfsplay.fr/files/2019/09/18/saturn_deepfearpal_eu_8quQTXe.jpg',
    'https://db.hfsplay.fr/files/2019/09/15/40eab794-d966-4815-9188-305423c05353_qNcCGnb.jpg',
    'https://db.hfsplay.fr/files/2022/11/07/Left_4_Dead_front_BWKM5VG.jpg',
    'https://db.hfsplay.fr/files/2019/09/21/66f8e692-a8d5-4d44-b93a-8ae9e1d2865b_zM0fmpg.jpg',
    'https://db.hfsplay.fr/files/2019/09/19/39ef996b-7afd-4e10-a565-45c7bef0f8ac_ZMeN9Ae.jpg',
    'https://db.hfsplay.fr/files/2019/10/17/Romance_of_the_Three_Kingdoms_VIII_USA_GLhv8Ye.png',
    'https://db.hfsplay.fr/files/2019/11/30/SLPS-01112-F-ALL_LNCbob7.jpg'
}


def clean_manifest(filepath):
    changed = False
    new_lines = []
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line_str = line.rstrip('\n\r')
            parts = line_str.split('|')
            if len(parts) > 1 and parts[1].strip() in BAD_COVERS:
                new_lines.append(parts[0].strip() + '\n')
                changed = True
            else:
                new_lines.append(line)
    if changed:
        print(f"Limpando manifest: {filepath}")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)

def clean_csv(filepath):
    if not os.path.exists(filepath):
        return
    changed = False
    
    with open(filepath, 'r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        if not fieldnames:
            return
        rows = list(reader)
        
    for row in rows:
        for field in ['cover2d_url', 'cover2d', 'image_url', 'cover3d_url', 'cover3d', 'thumbnail_url', 'marquee_url']:
            if field in row and row[field] in BAD_COVERS:
                row[field] = ''
                changed = True
                
    if changed:
        print(f"Limpando CSV: {filepath}")
        with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

for mf in glob.glob('catalog_manifest*.txt'):
    clean_manifest(mf)

for cf in glob.glob('info_from_hfsplay*.csv'):
    clean_csv(cf)
for cf in glob.glob('info_faltantes.csv'):
    clean_csv(cf)
for cf in glob.glob('info_ps2_com_covers.csv'):
    clean_csv(cf)
