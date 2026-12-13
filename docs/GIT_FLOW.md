# Git Flow — HordeDefence çalışma düzeni

## Branch'ler

| Branch | Ne için | Nereden açılır | Nereye birleşir |
|---|---|---|---|
| `main` | Sadece yayınlanmış/kararlı sürümler (`v0.1.0` gibi etiketli) | — | — |
| `develop` | Günlük entegrasyon; her şey önce buraya gelir | `main` | `release/*` üzerinden `main`'e |
| `feature/<ad>` | **Her özellik için bir branch** | `develop` | `develop` |
| `bugfix/<ad>` | develop'taki bir hata | `develop` | `develop` |
| `release/<sürüm>` | Sürüm hazırlığı (sadece düzeltme, yeni özellik yok) | `develop` | `main` + `develop` |
| `hotfix/<sürüm>` | main'deki acil hata | `main` | `main` + `develop` |

## İsimlendirme

- Küçük harf, tire ile: `feature/operator-optimization`, `feature/unity-character-import`, `feature/zombie-walker`.
- Bir branch = bir özellik. Bitince birleştir, branch'i sil.
- Commit mesajı: kısa, ne yaptığını söyleyen (Türkçe olabilir). Örn. `Operator: kiyafet alti yuzeyler silindi`.

## Akış

1. **Özellik başlat:** `develop`'u güncelle → `feature/<ad>` aç.
2. **Çalış:** küçük commit'ler; PC değiştirmeden önce branch'i push et.
3. **Bitir:** PR açılmaz; `feature/<ad>` doğrudan `develop`'a birleştirilir (`git merge --no-ff`, merge commit) ve push edilir, branch silinir.
4. **Sürüm:** `release/0.x.0` aç → son düzeltmeler → `main`'e PR → `v0.x.0` etiketi → `main`'i `develop`'a geri birleştir.

### Komut satırı (git-flow eklentisi gerekmez)

```powershell
# özellik başlat
git switch develop; git pull
git switch -c feature/operator-optimization
git push -u origin feature/operator-optimization

# özelliği bitir (PR yok, doğrudan merge)
git switch develop; git pull
git merge --no-ff feature/operator-optimization
git push
git branch -d feature/operator-optimization; git push origin --delete feature/operator-optimization
```

### GitHub Desktop

- **Branch → New branch…** → ad: `feature/...`, **Create branch based on: develop**.
- Commit → **Publish branch / Push origin**.
- Bitince `develop`'a geç → **Branch → Merge into current branch…** → `feature/...` seç → **Push origin**. (PR açılmıyor.)

## 2 PC kuralı

- Bir PC'de bırakmadan önce: commit + **push** (feature branch'i de).
- Diğer PC'de: **Fetch** → aynı `feature/...` branch'ine geç → **Pull**.
- Aynı `.blend` dosyasını iki PC'de aynı anda düzenleme (LFS kilidi kullanmıyoruz).

## Not: git-flow eklentisi

Bu düzen düz git ile uygulanıyor. `git flow feature start` gibi kısayollar istenirse "git-flow-next" ya da
"git-flow (AVH)" ayrıca kurulabilir; `.git/config`'deki `gitflow.*` ayarları (main/develop, `feature/` önekleri) hazır.
Bu ayarlar her klonda yerel olduğu için ikinci PC'de bir kez şunu çalıştır:

```powershell
git config gitflow.branch.master main; git config gitflow.branch.develop develop; git config gitflow.prefix.feature feature/; git config gitflow.prefix.release release/; git config gitflow.prefix.hotfix hotfix/; git config gitflow.prefix.bugfix bugfix/; git config gitflow.prefix.versiontag v
```
