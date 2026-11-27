"""Step 3 prompt and strict filtering against code-generated valid slots."""
import json

def bangun_prompt(candidates, count=3, original=None):
    return ('Anda adalah scheduling assistant. Pilih maksimal '+str(count)+
        ' alternatif HANYA dari kandidat berikut. Kapasitas dan bentrok telah diperiksa kode. '
        'Prioritaskan minimal disruption, pagi/siang. Kembalikan JSON {"ids":[0,1,2]} '
        'dengan ID unik yang tersedia. Output aplikasi memuat hari, jam, ruangan, reason. Kandidat:\n'+
        json.dumps([dict(c,id=i) for i,c in enumerate(candidates)],ensure_ascii=False) +
        ('\nJadwal asal: '+json.dumps(original,ensure_ascii=False) if original else ''))

def saring_saran(raw, candidates, limit=3):
    """Parse JSON, validate structure, whitelist room/capacity/conflict-safe slots."""
    try:
        values=json.loads(raw) if isinstance(raw,str) else raw
        if isinstance(values,dict): values=values['suggestions']
        if not isinstance(values,list): return []
        allowed={(c['hari'],c['jam'],c['ruangan']):c for c in candidates}
        result=[]; seen=set()
        for item in values:
            if not isinstance(item,dict): continue
            if any(not isinstance(item.get(k),str) for k in ('hari','jam','ruangan','reason')): continue
            key=(item['hari'],item['jam'],item['ruangan'])
            if key not in allowed or key in seen: continue
            original=allowed[key]
            if item.get('room_id',original['room_id'])!=original['room_id']: continue
            if original.get('lecturer_conflict'): continue
            result.append(dict(original,reason=item['reason'],source=item.get('source',original['source'])))
            seen.add(key)
            if len(result)>=limit: break
        return result
    except (ValueError,KeyError,TypeError): return []
