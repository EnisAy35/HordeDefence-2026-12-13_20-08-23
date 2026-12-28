# HordeDefence — Game Design Document (v0.4, taslak)

> Çalışma adı. Sürüm v0.4 — 2026-12-14. Bu belge yaşayan bir belgedir; her karar değiştikçe güncellenir.
> **[KARAR?]** ile işaretli maddeler henüz netleşmedi.

---

## 1. Tek cümlelik fikir

Bir şehrin ortasındaki tek bir sokakta, barikat duvarının önünde durmadan gelen zombi sürülerine karşı
**kontrol merkezini** savunurken, duvarın arkasındaki **üste** asker yetiştirip araç üretip bakımını yaptığın
3D savunma + üs yönetimi oyunu. Platform: **PC (Windows)**.

## 2. Ana Döngü

```
  ┌────────────── ÜS (duvarın arkası) ──────────────┐
  │ Asker yetiştir → Araç üret → Bakım/onarım → Yükselt │
  └───────────────┬────────────────────────────────┘
                  │ kaynak harca
                  ▼
  ┌────────────── CEPHE (duvarın önü) ──────────────┐
  │ Askerleri mevzilere yerleştir → Sürüyü durdur    │
  │ → Duvarı onar → Araçla karşı saldırı/keşif       │
  └───────────────┬────────────────────────────────┘
                  │ ölü zombi = hurda, keşif = erzak/yakıt
                  ▼
             kaynak kazan → tekrar üsse
```

- **Sürekli baskı:** Zombiler hiç durmaz; arada düşük yoğunluklu "akış", belirli aralıklarla büyük **Sürü Dalgası** (Horde Wave) gelir.
- **Kaybetme:** Kontrol Merkezi yok olursa oyun biter. Duvar yıkılırsa zombiler üsse girer (binalar ve araçlar hasar alır).
- **Kazanma** **[KARAR?]**: (a) Sonsuz hayatta kalma + skor (kaç gece dayandın) **ya da** (b) Kurtarma helikopteri gelene kadar N gün dayan (kampanya bölümleri). Öneri: önce (a), sonra (b) senaryoları.

## 3. Harita Düzeni (tek sokak)

```
 [ZOMBİ GİRİŞİ]  ← sokağın ucu, terk edilmiş arabalar, yıkık binalar
      │  ÖN SAHA (100–150 m): zombi yolu, tuzaklar, mayınlar, keşif hedefleri
      │
 ═════╪═════  BARİKAT DUVARI  (kapı + 4–6 asker mevzisi + kule yuvaları)
      │
      │  ÜS (60–80 m): Kışla · Garaj/Atölye · Depo · Cephanelik · Revir · Jeneratör
      │
 [KONTROL MERKEZİ]  ← sokağın arka ucu, korunacak ana yapı
```

Duvar tek parça değil, **segmentli** (sol–kapı–sağ); her segmentin ayrı canı var, mühendisler onarır.

**Test sokağı (TestArena, prototip ölçüleri):** sokak 28 m genişlik (4 şeritli 20 m yol + 2×4 m kaldırım).
Duvar koyu gri **demirden, iki katlı ve portatif**: orta kat 1,9 m'de (askerler pencerelerden ateş eder), üst kat 4,3 m'de; tepesi 5,9 m. Orta kata arkadaki rampalardan, üst kata duvarın içindeki merdivenden çıkılır.
Ana kapı yukarı doğru, iki kanat halinde açılır. Kapının iki yanında birer kişilik **gözetleme kulesi** var (zemin 6,4 m; duvarın üst katındaki askerin başının üstünde). Kuleye **yalnız arkadaki tırmanma merdiveninden** çıkılır; duvardan geçiş yoktur, zombiler tırmanamaz, merdiveni aynı anda bir asker kullanır.
Siper noktaları (`CoverPoint`) toplam 29 tane: duvar üstünde mazgal aralarında alçak, dişlerin arkasında yüksek siper; ayrıca sokakta 2 kum torbası yuvası (3’er nokta) ve bir kum torbası hattı. NavMesh testiyle 29’unun da erişilebilir olduğu doğrulandı.
Üssün içinde ikinci hat da var: iki kum torbası mevzisi ve kapının arkasında bir kum torbası hattı. Toplam 29 nokta.
Siper sistemi (Men of War tarzı) bu noktaları kullanır (§4.1).

## 4. Kamera ve Kontrol **[KARAR: A, Men of War tarzı]**

| Seçenek | Açıklama | Artı / Eksi |
|---|---|---|
| **A. RTS kamera (öneri)** | Eğik üstten bakış, kaydır/zoom/döndür, birimleri seç & emir ver | Üs yönetimi + savunma için doğal; sürü kalabalığını iyi gösterir |
| B. TPS/FPS komutan | Tek karaktersin, askerlere emir verirsin | Daha aksiyon; üs yönetimi zorlaşır |
| C. Hibrit | RTS + istediğin bir askerin/taretin kontrolünü alma | En eğlenceli ama en pahalı; A bittikten sonra eklenebilir |

Kontroller (A, Men of War tarzı tek tek asker yönetimi; prototipi `feature/unit-movement`'ta):

| Girdi | Eylem |
|---|---|
| Sol tık / sol sürükle | Asker seç / kutu seçimi (Shift = ekle-çıkar) |
| Çift sol tık | Ekrandaki aynı sınıftan askerlerin hepsini seç |
| Sağ tık / çift sağ tık | Yürü / koş (seçililer dizilişle hedefe gider) |
| Siperin yakınına sağ tık | Seçililer en yakın boş siper noktalarına dağılır. Hedefte askerin siper pozunda **beyaz yarı saydam hayaleti** görünür; asker yerine geçince ya da seçim bırakılınca kaybolur. Varınca zombi tarafına döner ve nişan alıp kolaçan eder (§4.1) |
| Fareyi siperin üstünde gezdirme | Sağ tıklamadan önce, askerlerin nereye yerleşeceği soluk hayaletlerle önizlenir |
| Sol alt panel: asker kartı | Tık = o askeri seç, Shift = ekle/çıkar, çift tık = kamerayı askere ortala |
| "TİM ALFA" butonu / liderin başındaki "A" işareti | Timin üç askerini birden seçer |
| X | Dur |
| Ctrl+1–9 / 1–9 | Grup ata / grubu seç |
| WASD-oklar, ekran kenarı | Kamerayı kaydır |
| Q/E, orta tuş sürükle, tekerlek | Döndür, eğ, zoom |

Teknik: NavMeshAgent (AI Navigation) + Humanoid Animator blend tree (Quaternius UAL, CC0) + Input System.
### 4.1 Siper Alma Mekaniği
- **Plan:** Sağ tıklanan noktaya 2 m içindeki en yakın kullanılabilir siper "çapa" olur; 7 m içindeki boş siperler mesafeye göre sıralanır ve askerler soldan sağa sırayla eşlenir. Siper bulamayan askerler kare formasyonla zemine gider.
- **Rezervasyon:** Her siper noktasında tek asker olur (`occupant`). Asker başka yere gönderilince siperi boşalır.
- **Önizleme:** Fareyle siperin üstünde gezinirken soluk hayaletler (alfa 0,2), sağ tıktan sonra hedefte hayalet (alfa 0,38) görünür. Hayalet asker yerine varınca ya da seçim bırakılınca kaybolur.
- **Varış:** Asker siperin `Facing` yönüne (zombi tarafı) döner ve "Siperde" durumuna geçer.
- **Siperde duruş (CQB):** Alçak siperde ayakta nişan alıp namluyla sağı solu kolaçan eder. Yüksek siperde (mazgal dişinin arkasında) namlu aşağıda (low ready) bekler. Çömelme klibi ateş altı için saklı.
- **Duruşu siper belirler (otomatik):** Siper emri verilince önündeki engelin boyu, arkasındaki zemin ve kenarları ölçülür. Asker silahını siperin üstünden çıkarabildiği en alçak duruşu seçer: diz çök → dizde biraz dikel (kum torbası, 0,78 m) → ayakta dizlerini kır (beton bariyer, 0,9 m) → tam ayakta (en fazla ~1,3 m). Daha yüksekse yandan bakar; yanı da kapalıysa ateş edemez, oyuncu yer değiştirene kadar bekler. **Oyuncunun yerleştirdiği asker siperini kendiliğinden hiç bırakmaz.** Önü uçurumsa (sur üstü) aşağıyı görmek için ayakta durur. Son ayar gerçek silaha göre yapılır (M249 daha alçak durduğundan asker biraz daha dikelir).
- **Alçak siper (kum torbası, parapet arası):** Asker arkasında çömelip saklanır; ara ara doğrulup siperin üstünden nişan alır, sonra yine çömelir.
- **Köşe siperi:** Asker çömelerek bekler, çömelik halde köşeden eğilip nişan alır.
- **Hayalet:** Askerin siperdeki bekleme duruşunu (çömelik ya da ayakta) gösterir.
- **Duvara yaslanma (Mixamo):** Yüksek siper ve köşede asker omzunu/sırtını siperin dibine verip bekler; yüzü bakacağı tarafa döner (sağ için aynalı). Bakarken yaslanmayı bırakıp yana çıkar.
- **Siperden çıkış (Mixamo):** Yaslanmış askere yürü/siper emri verilince "Emerge From Cover" ile dinamik bir adımla hedefe doğru siperden çıkar, sonra yürüyüşe geçer.
- **Yandan bakma (peek):** Yüksek siperde asker belli aralıklarla yana kayıp gövdesini o tarafa yatırır, nişan alıp kolaçan eder, sonra geri çekilir. Kayarken ve yerinde dönerken bacaklar adım atar.
- **İki kişilik siper:** Kapının üstündeki (x=1,5) mazgal dişi 2 m genişliğinde ve iki kişilik: soldaki asker soldan, sağdaki sağdan bakar. Diğer dişler 1 m ve tek kişilik; asker iki yandan da bakabilir.
- **Köşe siperi:** Kapı geçidinin iç köşelerinde; asker duvar köşesinden geçide doğru eğilip bakar.
- **Sonra:** Siperden ateş, siperin koruma etkisi (isabet/hasar azaltma), çömel/yat emri zombilerle birlikte eklenecek.

### 4.2 Silah Tutuşu ve CQB Duruşları
Ayrı silah klibi yok; Quaternius UAL hareket klipleri + Humanoid IK (`WeaponHolder`):
- **Nişan** (siperde, yürürken, beklerken): dipçik sağ omuz cebinde, gövde hafif sağa dönük (bladed) ve öne eğik, yanak dipçikte. Sol el kundak hattında kolun yetiştiği en ön noktayı tutar.
- **Kolaçan:** Bakış yönü Perlin gürültüsüyle sağa sola gezer (siperde ±32°, yürürken ±45°). Gövde ve baş LookAt IK ile döner, silah ve kollar onu takip eder.
- **Taşıma** (koşarken): silah göğsün önünde çapraz.
- Parmak kavrayışı ayrı bir Animator katmanından (AvatarMask: sadece parmaklar) gelir.
- Silahlar (gerçek silahlara dayalı, §4.6): Tüfekçi **M4A1**, Ağır Makineli **M249**, İstihkamcı **UMP45** (`Tools/Blender/build_weapons.py`).

### 4.3 Tim Sistemi ve Asker Paneli
- 3 asker **Tim Alfa**'yı oluşturur; tim lideri Tüfekçi (`Squad` bileşeni).
- Sol altta uGUI panel: "TİM ALFA" butonu + her asker için portre, sınıf ve durum (Hazır / İlerliyor / Koşuyor / Siperde) kartı. Liderin kartında "LİDER" etiketi var.
- Dünyada seçilen asker panelde yeşil yanar. Tim tamamen seçiliyse buton ve lider işareti yeşile döner.
- Liderin başının üstünde tıklanabilir "A" işareti tüm timi seçer.

### 4.4 Hedefleme ve Ateş (uygulandı)
- **Otomatik kilit:** asker menzilindeki (Tüfekçi 35 m, Ağır Silahçı 40 m, Mühendis 30 m) ve **gördüğü** (görüş ışını, siper/araç keser) en yakın zombiye kilitlenir. Asker **her yönü** görür (arka dahil). Zombinin göğsü, omuzları, başı ya da kalçasından biri açıksa görülür ve yalnız o noktadan vurulur; tamamen duvar arkasındaki görülmez. Kilit; zombi ölene, menzilden çıkana ya da yeni emre (yürü, siper, dur) kadar sürer. **Belirgin daha yakın** bir zombi gelirse ona geçilir (6 m içinde ve en az 1 m yakınsa hemen, değilse ~0,8 s sonra). Görülmeyen ya da namlunun ulaşamadığı hedef ~0,8 s sonra vurulabilen birine devredilir.
- **Zorunlu hedef:** askerler seçiliyken bir zombiye **sağ tık**: o zombiye kilitlenirler (kırmızı işaret). Yalnızca zombi ölünce ya da yeni emirle biter; menzil şartı yoktur.
- **Nişan:** durgun asker gövdesini hedefe çevirir (dönme klibiyle). Siperde gövde siper yönündedir; tehdit yandan ya da arkadan (70° dışından) gelirse asker **yerinden ayrılmadan** o yöne döner, tehdit bitince siperine geri döner. Yürürken ateş eder (isabet ×0,7), koşarken etmez.
- **Ateş:** namlu hedefe dönükken seri atış; namlu alevi + ışık, iz mermisi, geri tepme, isabette kan. İsabet mesafeyle düşer (Tüfekçi %70 → %30).
- **Durum:** panelde "Çatışmada" / "Hedefe ateş" / "Öldü".

### 4.5 Tim CQB Düzeni (uygulandı)
- **El işaretleri** (boş sol elle, emri ve ateşi geciktirmez): **İlerle** (yola çıkarken kol öne savrulur), **Dur** (varışta yumruk), **Hazır** (bazen başparmakla cevap). Aynı anda tek işaretçi; tek başına giden asker ve M249'cu işaret vermez. Ateş, şarjör ve dipçik işareti hemen keser.
- Birden fazla asker yürü emri alınca **gözetleme yönleri** dağıtılır (emir yönüne göre): 2 kişi → ön + arka; 3 → sol-ön, sağ-ön, arka; 4 → + sol yan; 5 → + sağ yan; 6+ → tam ön, arka çaprazlar… Tim büyüdükçe sıra eklenir.
- **Diziliş:** önü kollayanlar önde, yan gözcüler ortada kendi taraflarında, arka emniyet en arkada; iki kol, sıra aralığı ~1,75 m.
- **Taktik yürüyüş** (1,5 m/s): gövde gözetleme yönüne bakar, bacaklar ileri/geri/yana adım atar (Mixamo yürüme, geri yürüme, strafe; 2D yönlü blend). Arka emniyet geri geri yürür. Varınca herkes kendi yönüne döner. Koşuda düzen yok, varışta yönler alınır.
- Yürürken her asker yalnızca kendi bölgesindeki (±100°) zombiye kilitlenir; durunca en yakın görülene.
- **Ateş hattı:** siper dışında dururken bir askerin atış hattının önünde kalan arkadaş **diz çöker** ve diz çökmüş ateş eder. Yakın duran (2,5 m) ve aynı yöne ateş edenlerden en öndeki de diz çöker. Diğerleri onun üstünden ateş eder. Diz çökme çatışma boyunca sürer: hedef ölüp yenisine geçerken ya da şarjör değişirken kalkmaz (son nişandan sonra 3 s hafıza); yürü/siper emrinde hemen kalkar.
- **Siperlere giderken de** aynı düzen: tim birbirine yakın (8 m içinde) siperlere yürüyerek gidiyorsa yolda gözetleme yönleri dağıtılır, varınca herkes siper yönüne döner. Koşuda ya da dağınık siperlerde düzen yok.
- **Sıralı çıkış:** Siperdeki ya da duvara dizilmiş tim tek tıkla (yürüyerek) başka yere gönderilirse askerler tek tek çıkar: hedefe en uzak olan önce; her biri çıkmadan önce sıradaki arkadaşının omzuna sol eliyle vurur (~0,4 s, filmlerdeki gibi). Çift tıkla (koşu) hepsi anında çıkar. Yeni emir ya da X yalnızca seçili askerlerin sırasını iptal eder, diğerleri devam eder.
- **Duvar dibine dizilme (stack):** Kapı geçidinin iki yanındaki duvar dibine tıklanınca tim duvara yaslanıp geçide dönük tek sıra dizilir (0,8 m ara): öndeki geçide nişanda, diğerleri namlu aşağı bekler. Önizleme hayaletleri yerlerini gösterir.
- **Dost ateşi yok:** atış hattında ayakta bir arkadaş varsa asker o diz çökene kadar ateşi tutar.

Sonra eklenecek: çömel/yat emri, birden fazla tim, doğrudan kontrol (C seçeneği).

### 4.6 Silahlar, Şarjör Değiştirme ve Ekler (uygulandı)
| Sınıf | Silah | Kalibre | Şarjör | Menzil | Hasar | Atış arası | Değiştirme (dolu / boş) |
|---|---|---|---|---|---|---|---|
| Tüfekçi | M4A1 | 5.56×45 | 30 (+1 namluda) | 35 m | 20 | 0,085 s | 2,1 / 2,45 s |
| Ağır Makineli | M249 | 5.56×45 şerit | 200'lük kutu | 40 m | 16 | 0,08 s | 4,2 s |
| İstihkamcı | UMP45 | .45 ACP | 25 (+1 namluda) | 30 m | 22 | 0,1 s | 2,2 / 2,6 s |
- **Mermi biterse** asker hemen değiştirir (ateşi keser, hedefe dönük kalır). **Taktik değiştirme:** hedef yokken şarjör yarının altındaysa (M249'da çeyrek) değiştirir; 10 m içindeki arkadaşlar **sırayla** değiştirir (aynı anda değil). Dolu değiştirmede namludaki fişekle +1.
- **Animasyon (silaha göre, prosedürel IK):** silah göğüs önüne çekilip yana yatar, baş şarjör yuvasına bakar.
  - **M4A1:** şarjörü çek → (boşsa yere düşer) → yelek cebinden yenisi → tak, avuçla oturt → boşsa **sürgü tutucuya bas**.
  - **UMP45:** aynı; boşsa sol öndeki **kurma kolunu** geri çekip bırakır.
  - **M249:** kapak mandalı → **besleme kapağı açılır** → kutu çekilip yere bırakılır → kalçadaki yeni kutu takılır → şerit tablaya yerleştirilir → **kapak kapatılır**.
  - Boş şarjör/kutu fizikle yere düşer (görüş ışınını kesmez, 25 s sonra silinir).
- **Panel:** kartta "M4A1 27/30" (çeyreğin altında kırmızı), değiştirirken yüzde ve "Şarjör/Kutu değiştiriyor".
- **Ekler (altyapı hazır, oyunda seçim sonra):** her silahta yuvalar: Nişangah, Namlu ucu, Alt ray, Yan ray, Şarjör. Varsayılanlar ayrı parça (M4A1: kırmızı nokta, birdcage, dikey tutamak, PEQ; UMP45: kırmızı nokta, namlu ucu, dikey tutamak, fener; M249: namlu ucu, kapak rayında nişangah yuvası). `AttachmentData` (menzil/hasar/isabet/tepme/değiştirme süresi çarpanı, şarjör eki) `WeaponInstance.Equip` ile takılır; değerler `UnitCombat`a yeniden uygulanır.
- **Model ve hareketli parçalar:** silahlar tek doku atlasıyla (renk, normal, maske) çizilir; vida, dikiş, yazı ve aşınma dokudadır. Her atışta sürgü gidip gelir, tetik çekilir, M4'ün toz kapağı açılır, M249'un şeridi ilerler; şarjör bitince sürgü geride kalır (`Combat/WeaponMotion`).
- Kod: `Combat/WeaponData` (ScriptableObject, `Assets/Data/Weapons/WD_*`), `Combat/AttachmentData`, `Combat/WeaponInstance`, `Units/WeaponHolder.Reload.cs`; noktalar `Assets/Art/Weapons/WeaponPoints.json` (Blender yazar).

### 4.7 Dalgalar, Kapı ve Üs Savunması (uygulandı)
- **Dalgalar:** zombiler sokağın uzak ucundan (z ≈ -55) 2-4'lük gruplarla çıkar ve üsse **koşar** (Walker 2,2 / Female 3,0 / Runner 3,6 / Fat 1,3 / Brute 1,6 m/s). İlk dalga 20 s sonra, dalgalar arası 25 s; **N** sonraki dalgayı hemen başlatır. Sayı 8 + 4·(dalga−1); can her dalga +%8; tür seçimi ağırlıklı (`WaveSpawner.ZombieKind`): Runner ve Fat 2., Brute 3. dalgadan katılır, payları dalgayla artar.
- **Zombi hedef önceliği:** (1) kapı kapalıyken dışarıdaysa: dışarıdaki yakın asker, yoksa **kapı** (kanat boyunca yayılıp döverler); (2) kapı kırık/açık ya da içerideyse: **en yakın asker**; (3) asker kalmadıysa: **en yakın üs yapısı** (Kontrol Merkezi, Ana Üs Kamyonu).
- **Yapılar (`Structure` + `Health`, takım Structure):** Kapı 2500, Kontrol Merkezi 6000, Ana Üs Kamyonu 3000 can. Yapılar görüş ve mermiyi keser. Yarı canın altında duman; yıkılınca kararır ve yanar. Kapı kırılınca içeri devrilir, NavMesh açılır.
- **Kapıyı açma:** **G** ya da kapıya sol tık → iki kanat yukarı kalkar (2,2 s). Açıkken askerler dışarıdaki **ileri mevzilere** (jersey bariyerlerin arkası) çıkabilir, **zombiler de içeri girebilir**. Kapanırken geçitte biri varsa bekler ("geçit dolu"); kanat yoldayken biri hattına girerse geri açılır, geçit boşalınca kapanır. Kapının üstündeki köprüde duran asker geçidi doldurmaz. Açık kapı, kapı açıklığına sol tıkla kapanır. NavMesh geçişi kanatla birlikte açılıp kapanır. Kapalı kapıdan asker geçemez.
- **Sur dibine ateş:** duvarın dibindeki zombi gözden görünmez; asker **atış basamağında** (parapet arkası 35 cm yükselti) parapete yaslanıp gövdesini kenardan aşırır, mazgal aralığından aşağı ateş eder (namlu en çok 52° aşağı).
- **Yakın mesafe:** zombi 2,2 m içindeyse asker namlunun tam hizasını beklemeden ateş eder; 1,1 m içine girerse **dipçik darbesi** (prosedürel: geri çek, sert it): 30 hasar, zombi ~1 m geri sendeler, saldırısı kesilir; 1,3 s bekleme.
- **İki saldırı düğmesi** (üst orta): **Normal saldırı [N]** sıradaki dalga, **Sürü saldırısı [H]** sürü. Saldırılar şimdilik yalnız düğmeyle başlar (`autoWaves` kapalı; açılırsa eski geri sayım döner).
- **Sürü saldırısı:** 200 zombi aynı anda, omuz omuza (yarıçap 0,23 m), benzer hızla (2,5-3,4 m/s); canları türünün %35'i. Yaklaşık dörtte biri bina yüzlerinden gelir (yarısı doğrudan duvarda doğar, yarısı kaldırımdan tırmanır), %8'i kapı yerine çelik duvarın ön yüzünden tırmanır, kalanı kapıya yüklenir.
- **Dalga duvara çarpınca bölünür (kapı kapalıyken):** sokaktan gelenlerin %25'i askerlere bakmadan kapıya yüklenir, %12'si askerleri es geçip çelik duvara tırmanır, %20'si önce kapı önündeki askerlere saldırır ve onlar ölünce tırmanır, kalanı askerlere, sonra kapıya saldırır. Aynı anda en çok 24 zombi çelik duvarda; ağır zombiler tırmanamaz. Yolu kesilen tırmanıcı başka yerden dener.
- **İçeri girenler dağılır:** kapıdan giren zombi çelik duvarın üstündeki askerin peşine düşmez. Çoğu (%70) bir üs yapısı seçip çevresinde kendi yerine gider, askere ancak 6 m içindeyse saldırır; kalanı yerdeki en yakın askere, yoksa yine yapılara gider.
- **Duvardaki asker iki yana da ateş eder:** parmaklık korkuluklar görüşü ve mermiyi kesmez, kulenin arkası parmaklık. İçeri girmiş zombi dışarıda bekleyenden önceliklidir. Kör nokta: duvarın hemen dibi (üst kat ~5 m, kule ~12 m).
- **Çelik duvarın üstü:** tırmananlar oradaki askerlere paylaşarak saldırır (bir askerin başında 5 zombi varsa sonrakiler ötekilere koşar; kuleye çıkamazlar); bütün askerlerin başı doluysa 1-3 saniye içinde beklemeden üsse atlar ve binalara saldırırlar; asker kalmayınca ya da duvar baştan boşsa arkadan üsse atlar. Duvarda vurulan zombi ragdoll olarak düşer.
- **Oyun sonu:** **Ana Üs Kamyonu yıkılırsa "ÜS DÜŞTÜ"**; R ile yeniden. Panel: üst orta dalga/kalan/öldürülen, sağ üst yapı can çubukları.
- Kod: `Combat/WaveSpawner`, `Combat/Structure`, `UI/WaveHUD`, `Units/ZombieAI` (hedef önceliği), `UnitCombat.LeanOver` + `WeaponHolder` (sarkma pozu).

### 4.8 Patlayıcılar
Patlama yalnız alan hasarı değildir: zombiler merkezden dışarı savrulur, ölenler parçalanabilir, sağ kalanlar yere serilir ve birkaç saniye sonra kalkıp saldırıya döner. Ölüm sayısının üst sınırı vardır; asıl etki dağıtmaktır.

| Tür | Boy | En çok ölen | Yere serme yarıçapı | Kim kullanacak |
|---|---|---|---|---|
| El bombası | küçük | 4 | 2,9 m | askerler |
| Tank mermisi | orta | 5 | 4,5 m | zırhlı araçlar |
| Havan topu | büyük | 6 | 6,2 m | havan |

Şimdilik yalnız deneme paneli var (sürükle bırak; tuşlar B, C, V) ve askerler patlamadan zarar görmez. Bombayı atan asker, araç ve havan sonraki iş.

### 4.9 Yıkılabilir Çevre (plan, 2026-12-28)
Orta seviye: modeller Blender'da önceden parçalara bölünür, patlamada sağlam model parçalı olanla değişir. Anlık, her yerden kırılma yok (200 zombiyle ağır).

| Adım | İçerik | Bitti sayılır |
|---|---|---|
| 1 | Ortak yıkım kodu + sokaktaki 14 araba: ezilme, kopan kaput/kapı/teker, yanma, savrulma | Üç bomba da arabada farklı sonuç verir |
| 2 | Sokaktaki 20 bina: cephe ve çatı bölüm bölüm çöker, içi görünür, moloz kalır | Zombi tırmanma yolu ve yürüme alanı bozulmaz |
| 3 | Kendi binalarımız: Kışla, Garaj, Kontrol Merkezi can azaldıkça hasar alır, bitince çöker | İçindekiler ve üretim doğru kapanır |
| 4 | Küçük eşyalar: sandık, sokak lambası, kum torbası, moloz | Patlamada kırılıp savrulur |

Önerilen kurallar (onay bekliyor): el bombası araba ve küçük eşyaya, tank mermisi ve havan binalara da zarar verir; mermi yıkmaz. Sokak binası tümüyle yok olmaz, alt katı ve iskeleti kalır: tırmanan zombilerin yolu (`WallRoutes`) ve yükseltmeler oraya bağlı. Uçan parça sayısı sınırlı, duran parça donar.

## 5. Birimler

### 5.1 Askerler (Kışla'da yetişir)
| Sınıf | Rol | Maliyet (taslak) | Not |
|---|---|---|---|
| **Piyade** (Rifleman) | Standart atıcı | 50 Erzak, 20 Mühimmat | İlk birim |
| **Ağır Silahçı** (Heavy Gunner) | Kalabalığa karşı yüksek DPS, yavaş | 90 Erzak, 60 Mühimmat | Mevzide sabit en iyisi |
| **Mühendis** (Engineer) | Duvar/araç onarımı, tuzak kurma | 70 Erzak, 30 Hurda | Araç bakımının anahtarı |
| Keskin Nişancı | Uzak menzil, özel zombilere | sonra | M4 |
| Sıhhiyeci | Askerleri iyileştirir | sonra | M4 |

Askerlerin **deneyim (rütbe)**, **yorgunluk** ve **can** değeri var; ölürse kalıcı kaybedilir.

### 5.2 Zombiler
| Tür | Davranış |
|---|---|
| **Yürüyen** (Walker) | Yavaş, kalabalık, temel |
| **Koşucu** (Runner) | Hızlı, düşük can |
| **Kaba** (Brute) | Çok canlı, duvara ağır hasar |
| Tükürücü (Spitter) | Uzaktan asit, mevzideki askerlere |
| Tırmanıcı (Crawler/Climber) | Duvarı aşmaya çalışır |
| **Sürü Lideri** (boss) | Büyük dalgalarda, diğerlerini hızlandırır |

**Uygulanan 5 zombi** (Blender MPFB + prosedürel çürüme/kan dokusu, `Tools/Blender/build_zombies.py`; Mixamo zombi animasyonları):
| Zombi | Can | Hız | Hasar | Not |
|---|---|---|---|---|
| Yürüyen (yaşlı erkek, çizgili gömlek) | 180 | 0,6 m/s (aksayarak yürüme) | 15 | Sık sendeler |
| Kaba (iri, iş tulumu) | 450 | 0,5 m/s | 30 | Az sendeler |
| Koşucu (kadın, spor kıyafet) | 120 | 2,6 m/s (koşu) | 10 | Hızlı saldırı |
| Atlet (genç, ince, ceket) | 100 | 3,6 m/s dalgada | 8 | 2. dalgadan; en hızlı, en zayıf |
| Şişman (orta yaşlı, tişört) | 320 | 1,3 m/s dalgada | 22 | 2. dalgadan; yavaş, dayanıklı |

**Gore (parçalanma):** `Combat/ZombieGore`, model bağımsız (kemikleri Humanoid avatardan bulur; yeni zombi modeline ayar gerekmez). Mermi bölgeye göre isabet eder (gövde %36 / kafa %16 / kollar %26 / bacaklar %22); kafa ×2, uzuv ×0,75 hasar. Kola 40 hasar birikirse zombi yaşarken kol (ya da ön kol) kopar. Ölümcül kafa isabetinde kafa patlar (et parçaları, kan fışkırması, yakın duvara kan lekesi); ölümcül uzuv isabetinde %92 o uzuv kopar, ölümcül gövde isabetinde %20 rastgele bir uzuv kopar. Kopan parça fizikli düşer (25 s), güdükten kan fışkırır, yerde kan gölü yayılır. Sınırlar: en çok 40 parça, 50 kan gölü. Zombi FBX'leri Read/Write açık içe alınır (`CharacterImportSettings`).

**Koşu kişiliği:** `Units/ZombieGait`, her zombi doğumda rastgele bir koşu stili alır: tempo (±%15–30, klip hızı gerçek hıza eşitlenir), öne eğilme ve kamburluk, adımla yana yalpalama, kafa seğirmesi, bazılarında öne uzanan kollar, yolda zikzak (hedefe 3 m kalana kadar) ve arada tökezleme (bacağından vurulunca da). Hepsi animasyonun üstüne Humanoid kemiklerle eklenir, her modelde çalışır. Mixamo'dan ek koşu klibi `Zombie_Run2_Loop`, `Zombie_Run3_Loop`… adıyla `Assets/Art/Animations/Mixamo/` içine konursa builder onları da ekler ve her zombi rastgele birini seçer.

**Ragdoll ölüm:** `Combat/ZombieRagdoll`, model bağımsız. Canlıyken fizik gövdesi yoktur; ölüm karesinde son animasyon pozundan 11 parçalı ragdoll kurulur (kopan uzuvlar hariç). Zombi hareket hızını korur (koşarken yüzüstü kapaklanır), vurulan bölge mermi yönünde hafifçe itilir; diz ve dirsek tek yöne bükülür. Beden durunca (en çok 7 s) donar ve çarpışması kapanır (görüşü engellemez). Türe göre kalınlık/kütle (Şişman 1,45×, Kaba 1,2×).

Davranış: idle'da bekler (seğirme). 18 m'de asker fark eder ya da vurulunca saldırana yönelir, en yakın askere yürür ve pençeyle saldırır (darbe klibin %40'ında). Askere yol yoksa (sur üstü) yolun sonunda engeli döver. Vurulunca sendeleyebilir; ölümde ragdoll ile düşer (ragdoll yoksa öne/arkaya boş tarafa ölüm klibi), ceset 25 s kalır. Askerler 100 can; zombi pençesiyle ölebilir (Mixamo Death, silah yere düşer). Test: **Z tuşu** imlecin altına rastgele zombi koyar (dalga sistemi gelene kadar).

### 5.3 Araçlar (Garaj/Atölye'de üretilir)
| Araç | Rol |
|---|---|
| **Keşif Aracı** (hafif zırhlı 4x4) | Sokağın dışına keşif → erzak/yakıt getirir |
| **Zırhlı Personel Taşıyıcı (ZPT)** | Kapıdan çıkıp karşı saldırı, asker taşır |
| **İkmal Kamyonu** | Büyük keşif seferleri, çok kaynak |
| Taretli Araç / Tank | Geç oyun, duvarın önünde sabit savunma |

**Uygulanan ilk araç (2026-12-26): Devriye Aracı.** Garajda 20 sn'de üretilir, görünüşü Humvee gibidir (alçak, geniş, köşeli). Tavandaki halkada duran bir **nişancı asker** makineliyi iki eliyle kullanır (menzil 38 m): önce başını hedefe çevirir, tareti elle döndürür, kısa seriler atar, 100 mermide bir şeridi değiştirir (5,5 sn), hedef yokken etrafı kolaçan eder. Seçilip sağ tıkla sürülür.
- Araba gibi sürer: yerinde dönmez, virajda yatar. Arkadaki hedef 22 m'den yakınsa **geri geri** gider; daha uzaktaysa ya da yanda dönüş çemberine sığmıyorsa geri manevrayla burnunu çevirip ileri gider.
- Hızlıyken çarptığı zombiyi ezer; zombiler ona saldırabilir, canı bitince yanan enkaz kalır.
- Kendi (geniş) yol ağını kullanır: `Units/Vehicle`, NavMesh türü "Vehicle". Cephane şimdilik sınırsız.

**Araç bakımı (sonra):** Her aracın *Yakıt*, *Gövde Hasarı* ve *Parça Aşınması* değeri var. Kullandıkça aşınır;
Garaj'da mühendis atanırsa hurda harcayarak onarılır. Bakımı ihmal edilen araç seferde arıza yapabilir.

## 6. Üs Binaları
| Bina | İşlev |
|---|---|
| **Ana Üs Kamyonu** | Komuta aracı (kaybetme koşulu: yıkılırsa üs düşer) |
| **Kontrol Merkezi** | Ana yapı, yükseltmeler, radar (sonraki dalgayı gösterir) |
| Kışla | Asker yetiştirme kuyruğu, kapasite |
| Garaj / Atölye | Araç üretimi, bakım yuvaları |
| Depo | Kaynak kapasitesi |
| Cephanelik | Mühimmat üretimi, silah yükseltmeleri |
| Revir | Yaralı asker iyileştirme |
| Jeneratör | Elektrik → projektörler, elektrikli tel, taretler (gece önemli) |

### 6.0 Üs Alanına Bina Dikme (temel uygulandı, 2026-12-26)
Sağ alttaki **BİNA DİK** panelinden seçilir, yolun üstündeki ızgaraya yerleştirilir (mavi: olur, kırmızı: dolu). R döndürür, Shift ile arka arkaya dikilir, sağ tık vazgeçer. Bina önce şantiye olarak görünür, sonra yükselir.

| Bina | Süre | Üretir |
|---|---|---|
| **Kışla** (7x6 m) | 12 sn | Tüfekçi 8 sn, İstihkamcı 10 sn, Ağır Makineli 14 sn |
| **Garaj** (9x8 m) | 18 sn | Devriye Aracı 20 sn |

- Binaya tıklayınca üretim menüsü açılır; sıra, iptal ve yıkma vardır. Yeni askerler üçer kişilik timlere katılır (Alfa, Bravo…), sol altta tim sekmeleri çıkar.
- Asker sınırı 10; her Baraka yükseltmesi +20 ekler.
- Kapı önü ve siperler boş kalmalı; kaldırımlar dikilemez. Zombiler bu binalara zarar verebilir.
- Açık: maliyet (şimdilik ücretsiz).

### 6.1 Sokaktaki Binaları Yükseltme (temel uygulandı, 2026-12-25)
Sokaktaki her bina yükseltilebilir. Binanın **herhangi bir yerine** sol tık (bina açık mavi parlar) → menü → tür seçilir; "Eski haline döndür" geri alır. Şimdilik ücretsiz ve anında.

| Tür | Etki | Görünüş |
|---|---|---|
| **Baraka** | +20 asker yeri | Cepheden sarkan asker afişi, pencerelerde askerler, çatıda kum torbalı nöbetçi, mühimmat |
| **Sivil Merkezi** | 30 sivil yeri | Ev afişi, pencerelerde ve çatıda siviller, tüten baca, çamaşır ipi, sebze kasaları |
| **Teknoloji Merkezi** | Teknolojiyi açar | Radar afişi, dönen radar kulesi, sunucu dolapları, çanaklar, mavi ışıklı pencereler |

- Yerleşim otomatik: `BuildingSite.Scan` binanın sokak cephesini, pencerelerini, afiş yerini ve çatıdaki boş alanı modelden çıkarır. Yeni tür = yeni `BuildingUpgradeData` asset'i.
- Kapasiteler hesaplanır (`BuildingSite.SoldierCapacity`, `CivilianCapacity`, `HasTechnology`) ama asker yeri kışlanın sınırına eklenir; sivil kurtarma ve teknoloji ağacı henüz yoktur.
- Açık: maliyet, süre, seviye, binanın zarar görmesi.

### 6.2 Ele Geçirilen Binalar (yapılacak, 2026-12-28 istendi)
Üsse giren zombilerin bir kısmı yükseltilmiş sokak binalarına da girer. Bir binaya **2-3 zombi** girince içindekiler zombiye dönüşür ve **camlardan atlayarak, kapıdan koşarak** dışarı çıkar:

| Bina | Çıkan zombi |
|---|---|
| Sivil Merkezi | İçinde o an kaç sivil varsa o kadar (sivil yoksa çıkmaz) |
| Baraka | 20 (eklediği asker yeri kadar) |
| Teknoloji Merkezi | 10 |

Ön koşul: Sivil Merkezi için sivil sayısının tutulması (sivil kurtarma henüz yok). Açık soru: bina sonra yükseltmesini kaybeder mi, Baraka'nın verdiği asker yeri gider mi?

## 7. Kaynaklar
| Kaynak | Nereden | Nereye |
|---|---|---|
| **Erzak** | Keşif seferleri, ikmal düşüşleri | Asker yetiştirme, bakım |
| **Mühimmat** | Cephanelik üretimi, keşif | Ateş eden her birim harcar |
| **Hurda** | Ölü zombiler/enkaz, keşif | Onarım, inşaat, araç üretimi |
| **Yakıt** | Keşif | Araçlar, jeneratör |

## 8. Gün/Gece ve İlerleme
- **Gündüz:** akış zayıf → keşif seferi gönder, inşa et, onar.
- **Gece:** Sürü Dalgası; projektör/jeneratör kritik.
- Her gece zorluk artar (sayı, tür karışımı, boss).

## 9. Görsel Stil (Art Direction)

**Karar (2026-12-14): yarı-gerçekçi, modern özel kuvvet görünümü.** Referans tarz: günümüz Tier-1 özel kuvvet operatörleri
(multicam kamuflaj, plaka taşıyıcı yelek, high-cut kask + gece görüş, kulaklık, eldiven, dizlik). Tasarımlar özgündür;
hiçbir oyunun karakteri birebir kopyalanmaz. v0.1'deki kutu-kutu low-poly askerler "fazla yapay" bulunduğu için bırakıldı.

| Seçenek | Görünüm | Nasıl üretilir | Not |
|---|---|---|---|
| **A. Yarı-gerçekçi (öneri)** | Gerçek oranlı insanlar, PBR dokular, hafif stilize renk | MPFB2 temel vücut + Blender'da modellenen ekipman + Poly Haven/ambientCG dokuları | Asset başına daha çok emek, en iyi sonuç |
| B. AI ile görselden 3D | Değişken; bazen çok iyi, bazen "AI kokan" | TRELLIS.2 / Hunyuan3D / AssetFurnace (yerel GPU) | 12 GB VRAM sınırlı; çıktı temizlik (retopoloji) ister |
| C. Stilize low-poly (v0.1) | Oyuncak gibi, temiz | Mevcut script | Hızlı ama istenmedi |

Kurallar:

- **Ölçek:** 1 birim = 1 metre, askerler 1.76–1.92 m, gerçek insan oranları.
- **Sınıf okunabilirliği:** RTS kamerasından ayırt etmek için ekipman silüeti + renk vurgusu
  (Piyade = yeşil, Ağır Silahçı = kırmızı, Mühendis = turuncu omuz arması + kask bandı + yelek kimlik paneli;
  Piyade/Mühendis'te NVG, Ağır Silahçı'da hafif makineli + cephane kesesi, Mühendis'te sırtta kırıcı bar ve alet cepleri).
- **Dokular:** PBR (Base Color, Normal, Mask). Ortak kumaş/metal/deri materyalleri; karakter başına 1–2 doku seti (2048², oyunda 1024²'ye düşürülebilir).
- **Poligon bütçesi (LOD0 / LOD1 / LOD2):** asker 12k / 5k / 1.5k · zombi 8k / 3k / 1k (MPFB "proxy" düşük poli ağlarıyla) · araç 25k / 10k / 3k · bina 20k.
- **Kalabalık:** 300+ zombi için LOD + GPU instancing; uzak zombilerde VAT (Vertex Animation Texture).

### 9.1 Temsili Görseller (v0.4 operatörler, Blender önizleme)

![Operatörler — önden](../ArtSource/Previews/operators_v04_front.png)

*Soldan sağa: Piyade (yeşil; dörtlü NVG indirilmiş, coyote şarjör cepleri), Ağır Silahçı (kırmızı; kar maskesi, coyote yelek, büyük cephane cepleri),
Mühendis (turuncu; NVG kaldırılmış, alet cepleri, sırtta kırıcı bar). A-pozu; silahlar ayrı asset olarak el soketine takılır.*

Görsel dil (v0.4): **combat shirt** — haki/kum gövde, raglan dikişli multicam kollar ve omuzlar, dik multicam yaka + fermuar,
kol üstü cırtlı cepler, bilek cırtları; multicam pantolon (bol kesim, kargo cepleri, dizlik). **Plaka taşıyıcı** — plaka kesimli
(omuz köşeleri kesik) ön/arka panel, koyu kenar biyesi, yuvarlatılmış kenarlar, dolgulu omuz askıları, kanguru ön panel üzerinde
şarjörleri görünen cepler, idari cep, göğüs cırt paneli (sönük bayrak + sınıf arması), arka taşıma kulpu. Renk: ranger green
(Piyade, Mühendis) / coyote (Ağır Silahçı). Kask multicam kılıflı; koyu eldiven (açık renk boğum); kir/toz katmanı.
Şimdilik tüm operatörler beyaz tenli (ileride çeşitlilik eklenebilir).

![Operatörler — 3/4 açı](../ArtSource/Previews/operators_v04_threequarter.png)

![Yakın plan — kask, kulaklık, plaka taşıyıcı](../ArtSource/Previews/operators_v04_heads.png)

![RTS kamerasından okunabilirlik](../ArtSource/Previews/operators_v04_rts.png)

*RTS kamerasından: sınıf renk vurguları ve ekipman silüetleri (NVG, maske, cepler) ayırt edilebilir olmalı.*

### 9.2 Optimizasyon

Ölçüm (2026-12-14, v0.4, modifier'lar dahil): kaynak model **asker başına ~25–30k üçgen**, ~24 obje, ~22 materyal
(başlangıç 61k → v0.2 40k → v0.3 23–26k → v0.4 25–30k; artış yaka, kol cepleri ve kar maskesinden).

| Adım | Durum | Kazanç |
|---|---|---|
| Ağız kapalı → dişler kaldırıldı, gözler low-poly | ✅ | −8.7k |
| Kıyafet altındaki vücut yüzeyleri silinik (MPFB delete-group maskesi) | ✅ | dahil |
| Ekipmanda subdivision yok, bevel tek segment | ✅ | −14k |
| Vücut decimate %45 (yüz, boyun, eller korunur) — `optimize_operators.py` | ✅ | −8.7k |
| Bot decimate %35 (pantolon altında) | ✅ | −2.7k |
| Tüm ekipmanı vücutla **tek SkinnedMesh**'e birleştirme (silah ayrı, el soketinde) | ⏳ sıradaki feature | ~20 obje → 1 |
| Prosedürel kamuflaj/MOLLE/kir → **2048² doku atlasına bake** (Unity Blender node'larını okuyamaz) | ⏳ zorunlu | ~21 materyal → 2 |
| LOD1: MPFB `male1591` proxy + %40 decimate ekipman (RTS kamerasının varsayılan mesafesi) | ⏳ | ≤ 8k |
| LOD2: `proxy741` + kaba ekipman | ⏳ | ≤ 2.5k |
| Uzak mesafe: impostor / VAT (zombi kalabalığı için) | M4 | — |

**Hedef bütçe (Unity):** asker LOD0 ≤ 25k üçgen (yakın plan / üs), LOD1 ≤ 8k (savaş alanı, RTS kamera), LOD2 ≤ 2.5k, 1 SkinnedMeshRenderer, 2 materyal, 2 doku seti (BaseColor+Normal+Mask, 2048²);
zombi LOD0 ≤ 8k. Ekranda aynı anda ~30 asker + 300 zombi hedefi; SRP Batcher + GPU instancing, Animator culling (görünmeyeni canlandırma),
LOD Group ve uzak birimlerde düşük güncelleme sıklığı.

### 9.3 Çevre Görselleri (uygulandı, 2026-12-24)

Hava: **alacakaranlık** (alçak sıcak güneş, soğuk ortam ışığı, yanan araçlar ve sokak lambaları). Kaynakların tamamı Blender betikleriyle üretilir, dışarıdan asset yok.

| Teknik | Nerede |
|---|---|
| PBR dokular (9 set, 1024²: Albedo/Normal/Mask) | `Tools/Blender/build_env_textures.py` → `HordeDefence/Environment` (triplanar, UV gerekmez; kir, yosun, ıslaklık) |
| Noise displacement + prosedürel modelleme | `build_env_props.py` (moloz, kum torbası, bariyer, araçlar, kapı, projektör), `build_env_buildings.py` (20 cephe, kontrol merkezi, arka plan) |
| Subsurface | `HordeDefence/Character`: sarmal aydınlatma + arkadan geçen ışık (gerçek SSS değil, ucuz yaklaşım) |
| Hacimsel ışık | `VolumetricLightFeature` (yarım çözünürlük, 28 adım; güneş gölgesi + lamba/projektör/ateş) |
| Emissive, bloom, renk | Pencere, lamba, projektör; ACES, bloom, split toning, vinyet, hafif gren (`TestArena_Volume`) |
| Parçacık | Alev, kıvılcım, duman, kül, toz, rögar buharı |
| Instanced bitki | `InstancedFoliage` (~22 bin örnek: ot, çalı, sarmaşık, çam ormanı) |
| Gökyüzü, bulut gölgesi, yansıma | `Tools/Unity/SceneLighting.cs`: `HordeDefence/Sky`, `CloudShadows` (güneş çerezi), iki reflection probe, gürültüyle renk ve pürüz değişimi, dalgalı su birikintisi |
| Buhar, moloz kırıntısı, tente lambaları | `Tools/Unity/SceneDetails.cs`: 5 ızgara, ~2900 instanced parça, 7 gölgesiz lamba |

Oynanış etkilenmez: collider, NavMesh ve siper noktaları eski kutulardadır; yalnız mesh değişir ya da görseli gizlenir. `Visuals` kökünde collider yoktur.
Ölçüm (RTX 5070, 771×927 oyun penceresi, Editor): görseller kapalı 1,9 ms → açık 4,6 ms (218 fps); sis ~1 ms GPU, bitki ~1 ms CPU. Tam ekran ve zayıf ekran kartı ölçülmedi.

![Zombi tarafı](../ArtSource/Previews/visual_upgrade_street.jpg)
![RTS kamerası](../ArtSource/Previews/visual_upgrade_rts.jpg)

## 10. Asset Pipeline (Blender → Unity)

- **Kaynak dosyalar:** `ArtSource/Blender/**.blend` (Git LFS). Unity'ye **FBX** olarak export edilir → `Assets/Art/Models/<Kategori>/<Ad>.fbx`
  (Forward −Z, Up Y, Apply Transform, ölçek 1.0). Export script'i `Tools/Blender/` altında.
- **İnsan karakterler:** **MPFB2** (MakeHuman Plugin for Blender) ile temel vücut üretilir — açık kaynak, ürettiği içerik **CC0** (ticari oyunda serbest).
  MPFB'nin **"game engine" rig'i** kullanılır → Unity **Humanoid** avatarına eşlenir. Zombiler de aynı temelden (deforme vücut, yırtık kıyafet, çürük ten dokusu).
- **Ekipman:** Kask, yelek, çanta, silahlar Blender'da Python ile modellenir; PBR dokular Poly Haven / ambientCG'den (CC0).
- **Animasyon:** Ortak Humanoid iskelet sayesinde retarget edilebilir hazır setler:
  **Quaternius Universal Animation Library 1 & 2** (CC0, 250+ klip) ve **Mixamo** (Adobe, ücretsiz hesap). Oyuna özel klipler (duvara vurma, tırmanma, onarım) Blender'da yapılır.
    - Asker: Idle, Walk, Run, Aim, Fire, Reload, Hit, Death, Repair, Crouch-Fire
    - Zombi: Idle, Shamble, Run, Attack, Hit, Death, Climb, Bang-Wall
    - Araç: tekerlek/taret dönüşü kodla; kapı/kaput ayrı klip.
- **Lisans kuralı:** Her dış asset `docs/ASSET_LICENSES.md`'ye kaynak + lisansla yazılır. Sadece CC0 / CC-BY / ticari kullanıma açık lisanslar.

### 10.1 Araştırılan Araçlar (2026-12)
| Araç | Ne işe yarar | Lisans | Bu PC'de (RTX 5070 12 GB, 31 GB RAM) |
|---|---|---|---|
| **MPFB2** — github.com/makehumancommunity/mpfb2 | Blender içinde gerçekçi insan üretici, game-engine rig, düşük poli proxy | Eklenti GPL-3; üretilen içerik CC0 | ✅ GPU gerekmez — **ana öneri** |
| **Quaternius UAL 1 & 2** — quaternius.com | 250+ hazır humanoid animasyon | CC0 | ✅ |
| **Mixamo** — mixamo.com | Otomatik rig + binlerce animasyon | Ücretsiz (Adobe hesabı) | ✅ (sen indirirsin) |
| **Poly Haven / ambientCG** | CC0 PBR dokular, HDRI, sahne objeleri | CC0 | ✅ |
| **mcp-for-blender** (ahujasid) — github.com/ahujasid/blender-mcp | Blender MCP'ye Poly Haven, Sketchfab, Hyper3D Rodin, Hunyuan3D entegrasyonu | GPL-3 | ✅ (kurulum + bazı API anahtarları gerekir) |
| **TRELLIS.2** — github.com/microsoft/TRELLIS.2 | Görselden PBR dokulu 3D | MIT | ⚠️ 4B model; 12 GB'ta zorlanır |
| **Hunyuan3D 2.1** — github.com/Tencent-Hunyuan/Hunyuan3D-2.1 | Görselden 3D + PBR doku | Tencent Community (AB/UK/G.Kore hariç) | ⚠️ Şekil ~10 GB ✅, doku ~21 GB ❌ |
| **AssetFurnace** — github.com/Bingeljell/image-to-3dlab | Görsel → dokulu + rig'li + animasyonlu karakter (yukarıdakileri birleştirir) | Apache-2.0 | ⚠️ 16–24 GB VRAM önerilir. **Sadece bu orijinal repo**; aynı açıklamalı çok sayıda kopya/fork var |

## 11. Teknik Altyapı
- **Unity 6000.6** (bu PC'de kurulu: 6000.6.7f1), **URP**, 3D şablon.
- Paketler: Input System, Cinemachine (RTS kamera), AI Navigation (NavMesh), TextMeshPro / UI Toolkit.
- Mimari: ScriptableObject tabanlı veri (birim/araç/bina istatistikleri), basit state machine'li AI, object pooling (zombi + mermi).
- Kayıt: JSON save (M4).

## 12. Versiyon Kontrolü ve 2 PC ile Çalışma
- GitHub + **Git LFS**. Repo kökü = Unity proje kökü (`C:\Users\enisa\HordeDefence`, Unity 6000.6.7f1, branch `main`); Blender kaynakları `ArtSource/` altında (Unity bunları import etmez).
- **Git Flow:** `main` (sürümler) · `develop` (entegrasyon) · her özellik için `feature/<ad>` → PR ile `develop`'a. Ayrıntı: `docs/GIT_FLOW.md`.
- Kural: **PC değiştirmeden önce commit + push, yeni PC'de ilk iş pull.** Aynı `.blend`'i iki PC'de aynı anda değiştirme (LFS kilidi kullanılmıyor; Blender'ın dosyayı salt-okunur açmasına yol açıyordu).
- Unity sahne/prefab çakışmaları için UnityYAMLMerge (`.gitattributes` hazır).
- **Claude bağlamı:** Claude Code'un hafızası PC'ye özel; bu yüzden ortak hafıza **repo içinde**: `CLAUDE.md` + `docs/` (GDD, kararlar günlüğü). İki PC'de de Claude aynı bağlamla başlar.

## 13. Yol Haritası
| Kilometre taşı | İçerik | Bitti sayılır |
|---|---|---|
| **M0 – Plan & Pipeline** | GDD, repo, Unity projesi, 1 askerin Blender→Unity testi | Asker Unity'de animasyonla duruyor |
| **M1 – Savunma prototipi** | Gri-kutu sokak, duvar, zombi yürür/vurur, asker ateş eder, kaybetme | 5 dk oynanabilir |
| **M2 – Üs** | Kışla, kaynaklar, Kontrol Merkezi, UI | Asker yetiştirip duvara gönderebiliyorum |
| **M3 – Araçlar** | Garaj, üretim, bakım, keşif seferi | Araç döngüsü çalışıyor |
| **M4 – İçerik & Cila** | Gün/gece, yeni türler, ses, kayıt, performans (VAT) | Dikey dilim |
| **M5 – Demo** | Menü, ayarlar, build | Steam'e konabilir kalitede demo |

## 14. Açık Sorular
1. Kamera: A (RTS) mi, B mi, C mi? (Öneri: A)
1b. ~~Görsel stil~~ → karar verildi: yarı-gerçekçi modern özel kuvvet (§9).
2. Mod: Sonsuz hayatta kalma mı, N gün kampanya mı? (Öneri: önce sonsuz)
3. Ton: ciddi/askerî mi, hafif mizahi mi? (Öneri: ciddi ama renkli, stilize)
4. İsim: "HordeDefence" kalacak mı?

## 15. Karar Günlüğü
| Tarih | Karar |
|---|---|
| 2026-12-13 | Unity 6 + URP, Blender, GitHub + LFS; PC; ortak Humanoid rig; proje `C:\Users\enisa\HordeDefence` (OneDrive dışı) |
| 2026-12-13 | v0.1 low-poly askerler "fazla yapay" bulundu → yarı-gerçekçi stile geçiş önerildi (MPFB2 + PBR) |
| 2026-12-14 | Stil: modern özel kuvvet operatörleri (özgün tasarım). MPFB2 + MakeHuman CC0 paketi + Poly Haven dokuları kuruldu; 3 operatör v0.2 üretildi. Optimizasyon bütçesi §9.2 |
| 2026-12-14 | Diz çökme kararlı: çatışma hafızası (3 s) + hız histerezisi; hedef değişiminde otur-kalk (40 s'de 33 → 1) giderildi |
| 2026-12-14 | Silahlar gerçek silahlara dayalı: M4A1 / M249 / UMP45 (şarjör, kapak, kutu ve ekler ayrı parça). Şarjör değiştirme silaha göre farklı (sürgü tutucu, kurma kolu, kapaklı şerit kutusu); boş şarjör yere düşer, taktik değiştirme sırayla. Ek (attachment) altyapısı hazır, seçim ekranı sonra |
| 2026-12-14 | Temas: duran asker kendi hedefi yoksa 12 m içinde çatışan arkadaşının tehdidine döner (arka gözcü arkada beklemez), menzile girince ateş eder; arkadan gelen olursa en yakın görülene kilitlenir. Helikopter pisti ve zombi kapısındaki görünmez küre collider'lar (görüşü/mermiyi kesiyordu) ince kutuyla değiştirildi |
| 2026-12-14 | Tim içi itişme giderildi: emirde hedefe en yakın asker öncelikli (diğerleri yol verir), arkadakiler öndekini geçmeye çalışmak yerine sırada yavaşlar; ajan yarıçapı 0,38 (teçhizatlı gövde) |
| 2026-12-14 | Siperden/dizilmeden yürüyerek çıkışta sıralı çıkış + omuz vurma (koşuda anında); kapı yanlarında duvar dibine dizilme (stack) |
| 2026-12-14 | Kum torbası (diz boyu ~0,8 m) siperlerde asker diz çöküp torbaya yaslanarak ateş eder; duvar korkuluğunda (~1,1 m) ayakta. Siper önizleme hayaleti aynı duruşu gösterir. Askerler siper noktasına tam oturur (NavMesh kenar payı 0,3 m) |
| 2026-12-14 | Yakın siperlere giderken de CQB gözetleme yönleri; test için kontrol merkezi önünde tıklanınca zombi çıkaran kırmızı kapı |
| 2026-12-14 | Tim CQB: ölçeklenen gözetleme yönleri (ön çapraz ikili, arka emniyet, yanlar), taktik yönlü yürüyüş (geri/yan adım), ateş hattında öndeki diz çöker, arkadakiler üstünden atar; dost ateşi engeli |
| 2026-12-14 | Zombiler (Yürüyen, Kaba, Koşucu) + çatışma: askerler en yakın görünen zombiye kilitlenir (ölene / menzilden çıkana / yeni emre kadar), sağ tıkla zorunlu hedef; seri atış, iz mermisi, kan; zombi yakın dövüşü, can ve ölüm |
| 2026-12-14 | Operatörler v0.4: combat shirt referansı (haki gövde + raglan multicam kollar, yaka), yeni plaka taşıyıcı tasarımı, tüm askerler beyaz tenli, Ağır Silahçı'da kar maskesi |
| 2026-12-14 | Operatörler v0.3 (referans görsele göre): gri combat shirt, ranger green MOLLE yelek, dörtlü NVG / maske, kir; LOD0 bütçesi 25k'ya güncellendi, LOD1 8k |
| 2026-12-14 | Yandan bakarken komşu askere en az 0,75 m boşluk: dolu tarafa çıkılmaz, boş taraf seçilir (iç içe girme giderildi) |
| 2026-12-14 | Siperden bakma daha hızlı ve akıcı: yan adım bitmeden yaslanma başlamaz, yaslanmadan önce poz açılır; ±180° açı atlaması giderildi (el sıçraması ~7 kat azaldı) |
| 2026-12-14 | Siperde çoğunlukla ileri nişan (8–14 s nişan, 1,5–3 s saklanma), siperdeki asker kaçınma ile itilmez; yerinde dönme (Mixamo Turn 90) ve çömelme/kalkma klipleri |
| 2026-12-14 | Mixamo çömelme seti: alçak siperde diz çökme, köşede çömelik yan adım; Mixamo klipleri 180° ters geldiği için import düzeltmesi (askerler geri geri yürüyordu) |
| 2026-12-14 | Mixamo tüfekli yürüme/koşma/bekleme lokomotionu (yürüme 1,3, koşu 3,2 m/s eşikleri) ve siperden yana kayarken strafe |
| 2026-12-14 | Mixamo siper animasyonları (yaslanma, siperden çıkış) yerel kopya olarak eklendi; repo public olduğu için git dışı. Gövde hareketi Mixamo, silah/nişan IK |
| 2026-12-14 | Siperden yandan bakma (peek), tek kişilik mazgal dişleri + bir adet 2 m iki kişilik diş, köşe siperleri; dönüş ve kayma sırasında adım animasyonu, yumuşak geçişler (SmoothDamp) |
| 2026-12-14 | Silahlar + CQB duruşları (nişanlı kolaçan, bladed duruş, yanak dipçikte, sol el kundak ucunda); siperde ayakta nişan, yüksek siperde low ready |
| 2026-12-14 | Tim Alfa (lider: Tüfekçi) + sol alt asker paneli (uGUI + TextMeshPro); fareyle siper önizlemesi |
| 2026-12-14 | Siper emri + beyaz hayalet önizleme (Men of War tarzı). Hızlar: yürüme 2,0 m/s, koşu 4,2 m/s; animasyon oynatma hızı ölçülen doğal hıza göre ayarlandı |
| 2026-12-14 | Harita genişletildi (28 m sokak). Duvar üstüne yürüyüş yolu, parapet, mazgallar ve rampalar eklendi; siper noktaları (CoverPoint) yerleştirildi. Siper sistemi bir sonraki özellik |
| 2026-12-14 | Kontrol: Men of War tarzı RTS (sol tık seç, sağ tık yürü, çift sağ tık koş). Hareket: NavMesh + Humanoid Animator; DOTween/PrimeTween sadece UI/efekt. Feature branch'ler PR'sız doğrudan `develop`'a merge |
| 2026-12-14 | Git Flow'a geçildi: `develop` açıldı, her özellik `feature/*` branch'inde, `main` sadece sürümler |
| 2026-12-14 | Zombi dalgaları + kırılabilir kapı + yapı canları. Kaybetme koşulu **Ana Üs Kamyonu** (Kontrol Merkezi değil). Kapı G/tıkla açılır: açıkken askerler dışarı çıkar, zombiler girer. Duvara atış basamağı (35 cm) eklendi; askerler parapetten sarkıp sur dibine ateş eder. Dibe giren zombiye yakın atış + dipçik darbesi |
| 2026-12-18 | Zombi gore sistemi (Asset Store paketi yerine kodla, model bağımsız): kafa patlama, kol/bacak kopma, kan fışkırması ve gölü. 5 zombi türü: Atlet (Runner) ve Şişman (Fat) eklendi; dalga türleri veriyle tanımlanıyor (`ZombieKind`) |
| 2026-12-18 | Uzuv kopma oranları artırıldı; zombi ölümleri ölçülü ragdoll ile (`ZombieRagdoll`, ölüm anında kurulur, durunca donar) |
| 2026-12-18 | Zombi koşu kişiliği (`ZombieGait`): tempo, zikzak, eğilme, yalpalama, kafa seğirmesi, uzanan kollar, tökezleme; ek Mixamo koşu klipleri otomatik dağıtılır. Kan izleri yalnız sabit yüzeylere (havada kalan leke hatası) |
| 2026-12-21 | Kapı düzeltmeleri: köprüdeki asker kapanmayı engellemez; yarı açık kapı geçittekini ezmez, geri açılır; açık kapı açıklığa tıklayınca kapanır; kırılan kanat havada kalmayıp yere devrilir; NavMesh geçişi kanatla eş zamanlı |
| 2026-12-21 | Zombi havuzu: dalga, Z tuşu ve test kapısı aynı `ZombieSpawner.Spawn` yolundan doğurur; ceset süresi dolan zombi sıfırlanıp yeniden kullanılır |
| 2026-12-21 | Siper duruşu otomatik: `CoverPoint` engelin boyunu ve kenarlarını oyunda ölçer; asker diz çökme, dikelme, dizleri kırma, ayakta durma ya da yandan bakma arasından silahı siperin üstünde/yanında tutan en alçak duruşu seçer. Elle verilen `kneelFire` kaldırıldı |
| 2026-12-24 | Çevre görselleri yenilendi (§9.3): alacakaranlık, Blender'da üretilen PBR doku ve modeller, hacimsel ışık, instanced bitki. Harita düzeni ve collider'lar aynı; dış asset kullanılmadı |
| 2026-12-25 | Siperdeki asker kendiliğinden yer değiştirmez (görünmeyen zombi için başka sipere kayma kaldırıldı). Yerine sarkarak ateş düzeltildi: mazgal dişi yanındaki asker de boşluktan sur dibini vurur. Kan lekesinin kare parlaması giderildi |
| 2026-12-25 | Askerler her yönü görür ve en yakın zombiye döner: tim yürüyüşündeki açı sınırı kalktı, kilit artık ölene kadar sürmez, sağ tıkla seçilen hedef değişmez. Zombi beş noktadan biri açıksa görülür (araba arkası sorunu). Siperdeki asker arkadan gelene yerinden ayrılmadan döner (oyuncu isteği) |
| 2026-12-25 | Tim el işaretleri: gerçek piyade işaretleri (ilerle, dur, hazır) prosedürel IK + parmak pozlarıyla; klip gerekmez. "Düşman görüldü" denendi, oyuncu isteğiyle çıkarıldı. Kapatma: `Squad > signals > enabled` |
| 2026-12-25 | Yeni karakter modelleri (3 asker, 5 zombi): çok desenli kamuflaj, ayrıntılı teçhizat, Ağır Silahçı maskeli; normal + maske dokuları. Asker ~29,4k üçgen, §9.2'deki 25k hedefinin üstünde; sahnede 3 asker olduğu için kabul edildi (40 zombiyle 5,1 ms kare, RTX 5070). Zombi ~11,9k |
| 2026-12-25 | Kopan uzuv uçları: kırmızı küre yerine kesik genişliğine uyan yırtık et yüzeyi (`ZombieGore.TornMesh`, `CutRadius`) |
| 2026-12-25 | Koşu animasyonları çeşitlendi: zombilerde 5 ayrı Mixamo koşusu (dik, sarsak, yaralı, çok eğik, nadiren dört ayak), askerlerde taşıma stiline göre 3 ayrı tüfekli koşu (alçak, yüksek, tek elle namlu yukarı). Klip temposu gerçek hızı izler, zombi hızına uygun koşuyu seçer. Bütün Mixamo klipleri tek T-poz avatarını kullanır (diz ve ayak bozukluğunun nedeni buydu). Dört ayak %5 olasılıkla; hedefe 5 m kala ayağa kalkar |
| 2026-12-25 | Zombiler araba kaputunda doğmaz (inemeyip dalgayı kilitliyordu); NavMesh yükseklik ağıyla pişirilir (kum torbası yanında havada yürüme giderildi); tökezleme ve kafa seğirmesi yumuşatıldı; kadın zombinin saçı tek parça örtü + dağınık tutam olarak yenilendi |
| 2026-12-25 | Sahne ışığı yenilendi: akşam gökyüzü, kayan bulut gölgeleri, yansıtan su birikintileri, dans eden ateş gölgeleri, buhar, moloz ve tente lambaları. Ölçüm (Editor, 40 zombi): 5,6–6,1 ms; önceki 5,1 ms |
| 2026-12-25 | Beton duvarın yerine iki katlı, koyu gri demir duvar + iki gözetleme kulesi; kapı yukarı açılır. Kuleye yalnız arkadaki merdivenden **tırmanılır** (kodla kurulan hareket: el ve ayaklar basamaklara oturur, silah sırtta); duvardan kuleye geçiş yok |
| 2026-12-25 | Sokaktaki her bina yükseltilebilir: Baraka, Sivil Merkezi, Teknoloji Merkezi. Parçalar binaya otomatik uyar; maliyet ve seviye sonra kararlaştırılacak |
| 2026-12-26 | Üs alanı oyuncu tarafından inşa edilir: Kışla (asker) ve Garaj (devriye aracı), ızgaraya yerleştirme, sağ altta panel. Binanın her yerine tıklanır, seçili bina açık mavi parlar. Araç arkadaki hedefe geri geri gider |
| 2026-12-27 | Yeni silah modelleri ve atışta oynayan parçalar. Gözetleme kuleleri 5,2 m'den 6,4 m'ye uzatıldı: kuledeki asker duvardakiyle üst üste binmesin. |
| 2026-12-28 | Devriye aracı Humvee görünümünde; ateşi otomatik taret değil, taretteki asker yapıyor. Kamera gezinme sınırı kaldırıldı |
| 2026-12-28 | Sürü saldırısı: iki ayrı düğme, 100 zayıf zombi, bina yüzünden gelenler, çelik duvara tırmananlar, boş duvardan üsse atlama. Hazır paket kullanılmadı (NavMesh dik duvarda güvenilir değil); yol cephe haritasından hesaplanır. Sırada: 100'den çok zombi için hızlandırma, el bombası ve patlayıcılar (ragdoll savrulması) |
| 2026-12-28 | Sürü 200 zombi; kapıdan girenler yapılara dağılır; duvardaki ve kuledeki askerler içeriye de ateş eder |
| 2026-12-28 | Sürü kapı önünde üçe bölünür: askerlere, kapıya, duvara; tırmanma yalnız doğuşta seçilenlere bağlı değil |
| 2026-12-28 | Üç patlayıcı: el bombası (küçük), tank mermisi (orta), havan topu (büyük). Ölüm sayısı sınırlı, sağ kalan zombiler savrulup yerden kalkar. Unity'nin kendi fiziği kullanılır; Jolt için Unity'de yalnız topluluk bağlantısı var |
