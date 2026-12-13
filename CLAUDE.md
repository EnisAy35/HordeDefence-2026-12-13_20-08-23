# HordeDefence — Claude için proje notları

Bu dosya iki PC arasında Claude'un ortak hafızasıdır. Kararlar burada ve `docs/GDD.md` içinde tutulur.
Kullanıcıyla Türkçe konuş.

## Proje
- 3D PC oyunu: tek sokak, barikat duvarı önünde zombi sürüleri; duvar arkasında üs (asker yetiştirme, araç üretimi/bakımı); Kontrol Merkezi korunur.
- Tasarım: `docs/GDD.md` (her kararda güncelle, sonundaki Karar Günlüğü'ne satır ekle).

## Araçlar
- Unity 6000.6 + URP (Unity işlerinde `unity:using-unity` skill'ini kullan). Repo kökü = Unity proje kökü.
- Blender (MCP bağlantısı). Tüm 3D assetleri Claude üretir; kaynaklar `ArtSource/Blender/`, Unity'ye FBX olarak `Assets/Art/Models/` altına export edilir.
- Git + Git LFS, GitHub. Proje yolu: `C:\Users\enisa\HordeDefence` (OneDrive dışında tut). GitHub: EnisAy35 hesabı.

## Asset kuralları
- Görsel stil kararı bekliyor (GDD §9): öneri yarı-gerçekçi (MPFB2 + PBR). 1 birim = 1 m.
- Dış assetlerin kaynak ve lisansı `docs/ASSET_LICENSES.md`'ye yazılır (sadece CC0 / CC-BY / ticari serbest).
- İnsansı karakterler ortak iskelet: Unity Humanoid kemik isimleri (Hips, Spine, Chest, Neck, Head, Left/RightUpperArm, LowerArm, Hand, UpperLeg, LowerLeg, Foot). Rigid skinning (her parça tek kemiğe bağlı).
- Sınıf renkleri: Piyade = yeşil, Ağır Silahçı = kırmızı, Mühendis = sarı/turuncu.
- Poligon bütçesi ve araç listesi: GDD §9–10.
- v0.1 low-poly asker script'i: `Tools/Blender/build_soldiers.py` (referans; stil değişirse yerini alacak).

## Çalışma akışı (2 PC)
- PC değiştirmeden önce commit + push; yeni PC'de önce pull.
- `.blend` dosyaları LFS'te ve kilitlenebilir (`git lfs lock`).
