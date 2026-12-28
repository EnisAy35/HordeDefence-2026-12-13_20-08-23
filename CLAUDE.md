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
- Görsel stil: yarı-gerçekçi modern özel kuvvet (GDD §9). Özgün tasarım, başka oyunların karakterleri kopyalanmaz. 1 birim = 1 m.
- Her asset'te optimizasyon zorunlu: GDD §9.2 bütçesi (asker LOD0 ≤ 25k, LOD1 ≤ 8k üçgen, 2 materyal, tek SkinnedMesh).
- Dış assetlerin kaynak ve lisansı `docs/ASSET_LICENSES.md`'ye yazılır (sadece CC0 / CC-BY / ticari serbest).
- İnsansı karakterler ortak iskelet: MPFB `game_engine` rig'i (pelvis, spine_01-03, neck_01, head, clavicle/upperarm/lowerarm/hand_l|r, thigh/calf/foot/ball_l|r, parmaklar) → Unity Humanoid avatarına eşlenir. Ekipman ilgili kemiğe bağlı.
- Sınıf renkleri: Piyade = yeşil, Ağır Silahçı = kırmızı, Mühendis = turuncu (omuz arması, kask bandı, yelek paneli).
- Poligon bütçesi ve araç listesi: GDD §9–10.
- Operatör üretimi (Blender 5.3 + MPFB 2.0.18 eklentisi + MakeHuman CC0 sistem paketi gerekir):
  `Tools/Blender/build_operators.py` (vücut) → `Tools/Blender/build_operator_gear.py` (ekipman) → `Tools/Blender/optimize_operators.py` (decimate + üçgen raporu) → `Tools/Blender/preview_render.py` (render).
  Kaynak: `ArtSource/Blender/Characters/Operators.blend`. Eski v0.1 low-poly: `build_soldiers.py` / `Soldiers.blend` (referans).
- Unity'ye aktarım: `Tools/Blender/export_operators_unity.py` (Blender'da) → tek SkinnedMesh + 2048² BaseColor bake →
  `Assets/Art/Characters/Operators/SK_Operator_<Sınıf>.fbx`. Import kuralı `Assets/Editor/CharacterImportSettings.cs` (Humanoid, eksen bake, materyal yok).
- Oyundaki üç askerin son hali `Tools/Blender/build_soldier_gear.py -- <Ad> <çıktı>` ile çıkar (aşağıdaki iki betiği kullanır, yelek, kask ve kemeri yeniler). Kask üçünde aynı kamuflajdadır, sınıf rengi kaskta değil omuz, göğüs, sırt ve kol armasındadır.
- Güncel modeller `Tools/Blender/upgrade_characters.py` + `operator_gear_v2.py` ile üretilir (kaynak `ArtSource/Blender/Characters/Upgraded_<Ad>.blend`); eski betikler yalnız temel gövde içindir. Malzeme `M_{Operator,Zombie}_<Ad>`: `_BumpMap`, `_MaskMap` (R=AO, G=pürüzsüzlük, B=cilt, A=metal), `_UseMaps`=1.
  Prefab + test sahnesi: `unity command script run --file Tools/Unity/BuildTestArena.cs --entry BuildTestArena.All`
  (`Assets/Prefabs/Units/Operator_*.prefab`, `Assets/Scenes/TestArena.unity`). Unity kontrolü `com.unity.pipeline` CLI ile (`unity command ...`).
- İkinci PC'de MPFB kurulumu: Blender > Extensions'tan "MPFB" kur, MPFB panelinden MakeHuman system assets (CC0) paketini yükle.

## Git Flow (zorunlu) — ayrıntı: `docs/GIT_FLOW.md`
- `main` = sadece sürümler (etiketli). `develop` = entegrasyon. **Her özellik için `feature/<kisa-ad>` branch'i `develop`'tan açılır** ve bitince **PR açmadan doğrudan** `develop`'a merge edilir (`git merge --no-ff`) ve push edilir (kullanıcı kararı, 2026-12-14).
- Hata: `bugfix/<ad>` (develop'tan), acil sürüm hatası: `hotfix/<sürüm>` (main'den), sürüm: `release/<sürüm>`.
- Claude: yeni bir özelliğe başlamadan önce `develop`'u güncelle ve uygun `feature/...` branch'ini aç; `main` veya `develop`'a doğrudan özellik commit'i atma. Birleştirme ve push öncesi kullanıcıya sor.

## Çalışma akışı (2 PC)
- PC değiştirmeden önce çalıştığın branch'i commit + push et; yeni PC'de fetch → aynı branch → pull.
- `.blend` dosyaları LFS'te (kilit yok: `lockable` dosyayı salt-okunur yapıp Blender kaydını bozuyordu). Aynı .blend'i iki PC'de aynı anda düzenleme.

## Zombiler ve çatışma
- Modeller: `Tools/Blender/build_zombies.py` (MPFB, `ZB_` öneki) → `export_operators_unity.py` aynı betik, exec öncesi `HD_PREFIX="ZB_"`, `HD_NAME="Zombie"`, `HD_OUT=...Characters/Zombies` tanımlanarak. Çıktı `Assets/Art/Characters/Zombies/SK_Zombie_<Tür>.fbx`.
- Kod: `Combat/Health` (takım listeleri, görüş ışını, boş düşüş yönü), `Units/ZombieAI`, `Units/UnitCombat` (hedef kilidi + ateş), `WeaponHolder` (hedefe nişan, geri tepme, ölümde silah düşer), `Combat/ZombieSpawner` (Z tuşu). Ayarlar `BuildTestArena` içindeki `WeaponDefs` (→ `Assets/Data/Weapons/WD_*`) ve `ZombieTypes` tablolarında.
- Gore: `Combat/ZombieGore` (kemikler Humanoid avatardan; kopan uzuv `BakeMesh` + boneWeights ile ayrılır, kemik LateUpdate'te 0 ölçeğe çekilir). Mesh okunabilir olmalı: `CharacterImportSettings` `/Zombies/` altındaki FBX'lerde Read/Write açar. İsabet bölgesi `UnitCombat.Shoot` → `PickHitPoint`/`PreHit`. Materyaller builder'da `GoreMaterials()`. Ölüm: `Combat/ZombieRagdoll` (ölüm karesinin LateUpdate'inde kurulur, `ZombieGore.IsCollapsed` kemiklerini atlar; varsa `ZombieAI.OnDied` ölüm klibini oynatmaz; durunca kinematic + collider kapalı). Koşu kişiliği: `Units/ZombieGait` (LateUpdate'te kemik katmanı, yalnız görünürken; `Tempo`/`RunStyle` animator parametreleri; ek koşu klipleri `Zombie_Run2_Loop`... builder'da `RunStyles` ağacına girer). Kan izleri `ZombieGore.SurfaceRay` ile yalnız sabit görünür yüzeylere. 5 tür: Walker, Brute, Female, Runner, Fat; yeni tür = `build_zombies.py` `ZOMBIES` + builder `ZombieTypes` + `WaveSpawner.DefaultKind` (yalnız bazılarını kurmak için `HD_ONLY`).
- Dalgalar/üs (GDD §4.7): `Combat/WaveSpawner` (N: sonraki dalga), `Combat/Structure` (kapı/bina/HQ canı, kapı G ile açılır, HQ yıkılınca oyun biter), `UI/WaveHUD`. Zombi hedef önceliği `ZombieAI.Think`. Sur dibine sarkma: `UnitCombat.LeanOver`, `WeaponHolder.FindEdge`.
- Silahlar (GDD §4.6): M4A1/M249/UMP45, Blender `build_weapons.py` (boş sahnede de çalışır) FBX + `WeaponPoints.json` yazar. Şarjör değiştirme `WeaponHolder.Reload.cs` (anahtar zamanlı IK), cephane `UnitCombat`, ekler `WeaponInstance.Equip(AttachmentData)`.
- Sürü saldırısı: `WaveSpawner.StartHorde` (H ya da düğme; sayı ve oranlar `WaveSpawner` alanlarında). Duvarda ilerleyen zombi `Units/WallCrawler` (o sırada `ZombieAI.Driven` açık, NavMeshAgent ve `ZombieGait` kapalı); yolu `Combat/WallRoutes` verir. **Bina, tente, cephe ayrıntısı ya da çelik duvar değişirse `Tools/Unity/HordeWalls.cs` yeniden çalıştırılır.** Dalgalar kendiliğinden gelmez (`autoWaves` kapalı)
- Patlama: `Explosion.At(ExplosiveKind, nokta, atan)` (`Combat/Explosion`); değerler ve görsel `Resources/Fx/Explosion_<tür>` prefab'ında, `Tools/Unity/Explosions.cs` (`Explosions.Apply`) kurar: değeri orada değiştir. Sağ kalanı `Units/ZombieKnockdown` yere serer ve kaldırır, ölü ragdoll `ZombieRagdoll`. Deneme paneli `UI/BombPanel` (B / C / V).
- Parmaklık korkulukların collider'ı `Health.SeeThroughLayer` katmanında (yürümeyi keser, görüş ve mermi geçer); yeni görüş/mermi ışını `Health.SightMask` kullanmalı
- Zombi havuzu: her doğum `ZombieSpawner.Spawn`dan geçer; ceset süresi dolunca `ZombieAI.Release` her şeyi sıfırlar (`Health.Revive`, `ZombieGore.ResetBody`, `ZombieRagdoll.ResetBody`, kemik pozu), `Respawn` geri çıkarır. Zombiye yeni durum/bileşen eklenirse buralarda sıfırla ve Play modunda `unity command script run --file Tools/Unity/ZombiePoolCheck.cs --entry ZombiePoolCheck.Run --timeout 60` çalıştır. Zombinin `Died` olayına dışarıdan abone olan, ölümde aboneliği bırakmalı.
- Test zombi kapısı: `ZombieSpawnPad` (sahne `ZombieSpawnPad`, kontrol merkezi önü z=42,5); sol tık `SelectionManager.ClickSpawnPad` → bir zombi, hemen saldırır (`ZombieAI.Alert`). Siper emrinde tim düzeni: `SelectionManager.CoverSectors`.
- Sıralı çıkış / stack: `SelectionManager` emirleri `Order()` ile toplar, `Dispatch` siperde/dizilmede olanları `Staggered` ile sırayla çıkarır (`WeaponHolder.TapShoulder` omuz vurma IK). Sırası gelmeyenler `waiting`'de durur; yeni emir ya da X yalnız seçililerin bekleyen emrini siler (`CancelWaiting`), bekleyenin siperi `waitingCover` ile ayrılmıştır. Duvar dibi hatları `StackLine` (sahnede `StackLine_L/R`), `UnitController.StackAt`.
- El işaretleri: `SquadSignals` (kim, ne zaman; `Squad.signals` alanı) + `WeaponHolder.Signals.cs` (sol el IK, parmak pozları). Yeni varsayılan süre kodda değişirse Unity eski değeri tutabilir: prefabı yeniden import et.
- Koşu stilleri: klipler `Assets/Editor/RunStyles.cs` ile controller ve prefablara bağlanır; koşu klibi değişince `RunStyles.Apply()` çalıştır. Zombi: `ZombieGait.runs` (tempo, eğiklik, `crawl`); asker: `WeaponHolder.Run.cs` `RunPoses[]` (silah yeri). `Cover_` dışındaki Mixamo klipleri `Cover_Idle.fbx` avatarını kullanır (`AnimationImportSettings`). Klip yoksa eskisine düşer.
- NavMesh'i `BuildTestArena.BakeNavMesh` ile pişir (sahneyi yeniden kurmaz); `NavMeshSurface.buildHeightMesh` açık kalmalı.
- Görüş/hedef: `UnitCombat.FindBest/Reconsider` (en yakın, histerezisli), `Health.ClearPoint` (5 gövde noktası), `UnitController.CoverTurned` (siperde yerinde dönme). Atıştan önce `MuzzleClear` namlunun önünü sınar.
- Play testi sürerken düzenleme modunda asker/zombi kopyası oluşturma: statik listelerde silinmiş nesne kalır, askerler ateş edemez.
- Tim CQB: `SelectionManager.Formation` gözetleme yönü dağıtır (`Sectors(n)`), `UnitController.SetSector` + `UpdateWatch` (Animator `Tactical` 2D yönlü blend: MoveX/MoveZ, hız `TacticalSpeed` 1,5). Diz çökme/dost ateşi: `UnitCombat.UpdateKneel`, `FrontOfLine`, `FriendBlocking`.
- Siperdeki asker emir almadan yerini **hiç** değiştirmez (eski `RelocateIfBlocked` kaldırıldı, geri eklenmesin). Sur dibindeki zombiye olduğu yerden sarkarak ateş eder: `UnitCombat.LeanOver`, `WeaponHolder.FindEdge/LeanBlocked` (yana kayınca yeniden ölçülür). İki yanı da dolu mazgal dişindeki asker ateş edemez, bekler. Dar yolda arkadaşa takılan asker 1 s sonra kaçınmayı kapatıp geçer (`UnitController.UpdateJam`).
- Siper duruşu: `CoverPoint.Measure` engeli ölçer (`Top`, `IsLow`, `KneelFire`, `AimShift`, `PeekLeft/Right`); `height` yalnız önünde engel yoksa kullanılır. `WeaponHolder.ApplyCoverShift` kalçayı kaydırır, `MeasureGunLift` gerçek namlu yüksekliğine göre düzeltir. Yeni siper koyarken duruş ayarlamaya gerek yok.
- Ayak zemin IK: `WeaponHolder.GroundProbe` (kalçayı alçaktaki ayağa indirir, gövde okunmadan önce) + `GroundFeet` (ayak hedefi zemine, taban eğime). Sarkarken ayaklar gövdeyi `leanFeetFollow` oranında izler.
- Dikkat: `UnitCombat` `[RequireComponent(UnitController)]`; builder'da `UnitController` önce eklenmeli (yoksa iki kopya oluşur). Domain reload kapalı: statik listeler `RuntimeInitializeOnLoadMethod` ile sıfırlanır.

## Çevre görselleri (GDD §9.3)
- Kurulum: `unity command script run --file Tools/Unity/VisualUpgrade.cs --entry VisualUpgrade.All --timeout 100`. Tekrar çalıştırılabilir; `Visuals` kökünü silip yeniden kurar, o kökün altında elle değişiklik yapma. **`BuildTestArena.All`/`Scene` sonrasında yeniden çalıştır** (builder sahneyi kutularla kurar).
- Blender (arka planda): `blender -b --factory-startup -P Tools/Blender/build_env_{textures,props,buildings,foliage}.py [-- Ad ...]`. Ortak yardımcı `hd_env.py`; `SM_Bld_<i>` numarası binanın `Environment` altındaki sırasıdır, düzen değişirse önce `Tools/Unity/ExportEnvLayout.cs`.
- Yeni model: materyal yuvası adla eşlenir (`VisualUpgrade.Slot`); ölçekli kutunun yerine geçecekse `Fit` kullan, collider'a dokunma.
- Silahlar: model ve doku `Tools/Blender/build_weapons.py` (parça ve hareket tablosu `Assets/Art/Weapons/WeaponPoints.json`), kurulum `Tools/Unity/WeaponUpgrade.cs` (`WeaponUpgrade.Apply`, tekrar çalıştırılabilir; prefab bağlantılarını korur, `BuildTestArena.Weapons` yerine bunu kullan). Hareketli parçalar: `Combat/WeaponMotion`.
- Demir duvar ve kuleler: model `Tools/Blender/build_steel_wall.py -- --export`, sahne `Tools/Unity/SteelWall.cs` (`SteelWall.Apply`, tekrar çalıştırılabilir; ardından `BuildTestArena.BakeNavMesh`). Ölçüler iki dosyada da aynı olmalı. Merdiven: `Ladder` + `LadderClimber` (NavMeshLink, alan 3 = Ladder; zombiler bu alanı kullanmaz). **`BuildTestArena.All` ve `VisualUpgrade.All` çalıştırılmaz:** kullanıcının elle yerleştirdiklerini siler.
- Üs binaları ve araç (GDD §5.3, §6.0): modeller `Tools/Blender/build_base_buildings.py`, kurulum `Tools/Unity/BaseBuildings.cs` (`Core`: parlama özelliği + araç yol ağı, zemin değişince yeniden; `Apply`: prefab, tanım, panel). Kod: `Buildings/BaseBuilding` (inşaat, üretim sırası), `UI/BuildPanel` (yerleştirme), `UI/BuildingMenu`, `Units/Vehicle`. Tıklama `BuildingPicker.Pick` ile yapılır (collider değil, ekran ışını + bina hacmi); parlama `Visuals/HighlightFeature`. Menü kartı resimleri `Assets/Art/Textures/UI/Card_*.png`.
- Devriye aracı (Humvee): model `Tools/Blender/build_humvee.py` (`build_base_buildings.py` içindeki eski araç modelini dışa aktarma, üstüne yazar), taretteki asker `Units/TurretGunner` (klipsiz, kollar IK; `Vehicle` ateş, geri tepme ve şerit değiştirme durumunu verir).
- Bina yükseltmeleri: modeller `Tools/Blender/build_upgrade_props.py` ve `build_upgrade_people.py`, kurulum `Tools/Unity/BuildingUpgrades.cs` (`BuildingUpgrades.Apply`, tekrar çalıştırılabilir; bina modeli değişirse yeniden çalıştır, ölçüm sahnede saklanır). Penceredeki insanlar `HordeDefence/WindowPerson` shader'ı ile çizilir (binanın içi doludur).
- Işık ve ayrıntı: `Tools/Unity/SceneLighting.cs` (`SceneLighting.Apply`) ve `SceneDetails.cs` (`SceneDetails.Apply`). İkisi de tekrar çalıştırılabilir, nesne taşımaz. Büyük bir yapı değişirse `SceneLighting.Apply` yeniden çalıştırılır (yansıma probları yeniden pişer).
- Denetim: `Tools/Unity/Shots.cs` (`Shots.All` → `Temp/Shots`), `Tools/Unity/PerfCheck.cs` (Play modunda). Unity penceresi arkadayken Play modu ilerlemez; testten önce `Application.runInBackground = true` yap.

## Mixamo animasyonları (yerel, git dışı)
- `Assets/Art/Animations/Mixamo/` `.gitignore`'da: Mixamo lisansı ham dosyaların herkese açık repoya konmasına izin vermiyor (repo public).
- İçerik: `Cover_Idle` (duvara yaslanma), `Cover_Emerge` (siperden çıkış, root motion), `Cover_Enter`, `Strafe` (sağ), `Strafe2` (sol), `RifleIdle_Loop`, `Walk_Loop`, `Run_Loop`, `WalkBack_Loop`, `RunBack_Loop`, `Fire`, `Death`, `KneelIdle_Loop` (Rifle Kneel Idle), `CrouchIdle_Loop`, `CrouchAim_Loop`, `CrouchWalk_Loop`, `CrouchLeft_Loop`, `CrouchRight_Loop`, `CrouchToStand`, `TurnL_Loop`, `TurnR_Loop`, `CrouchTurnL_Loop`, `CrouchTurnR_Loop` (Turn 90 Left/Right, Crouching Turn 90 Left/Right). Zombi: `Zombie_Idle_Loop` (Zombie Idle), `Zombie_Walk_Loop`, `Zombie_Run_Loop` (Zombie Running; isteğe bağlı çeşitler `Zombie_Run2_Loop`, `Zombie_Run3_Loop`...), `Zombie_Attack` (Swipe), `Zombie_Punch`, `Zombie_Hit` (Reaction Hit), `Zombie_DeathBack` (Zombie Death), `Zombie_DeathFwd` (Zombie Dying); bunlar yoksa builder zombi prefablarını kurmaz. `*Death*` klipleri kökte yerinde oynar (gövde kaymaz). `StandToCrouch_Rev.anim` builder tarafından CrouchToStand ters çevrilerek üretilir. Cover_* dışındaki Mixamo kliplerine import sırasında 180° kök dönüş düzeltmesi uygulanır (X Bot klipleri ters gelir). Kaynak: kullanıcının Mixamo indirmeleri (X Bot, Shooter Pack). Lokomotion Mixamo varsa onu, yoksa Quaternius UAL kullanır.
- Diğer PC'de: dosyaları aynı adlarla bu klasöre kopyala, sonra `BuildTestArena.All` çalıştır. Dosyalar yoksa builder duvara yaslanma/çıkış durumlarını eklemez, askerler eski davranışa (IK ile bakma) döner.
