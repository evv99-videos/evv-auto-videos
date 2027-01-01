# EVV auto videos (Empty Vloggers & Vlogs)

Drive folder me recording daalo. System khud edit karke YouTube par daalta hai. Claude ya paid tool ki zarurat nahi.
RTU, IGNOU aur CRASH is Live se koi connection nahi.

| Drive folder | Kya banta hai |
|---|---|
| **Vlogs** | 9 minute tak ka video (Sunday 11 AM, aapke intro ke saath) + 2 Shorts |
| **Events** | 1 Short, turant line me sabse aage |
| **Gaming** | Ek recording se 3 tak Shorts |

Roz 2 Shorts (1 PM aur 6 PM) aur Sunday 11 AM par 1 lamba video. Video pehle ban kar YouTube par schedule hoti hai aur apne time par khud **Public** hoti hai.
**Ek vlog ke kai tukde:** `Vlogs` ke andar ek folder banao (naam = vlog ka naam) aur saare tukde aur photos usme daalo. Photo apne time par 3.5 second dikhti hai. Poori video shooting ke order me banti hai, transition aur music ke saath, 45 minute tak. Sirf faltu hissa katta hai: kaali ya dhundhli picture, ruki hui picture jisme koi nahi bol raha, aur galti se boli hui lines. Ye band karna ho to `cut_useless` ko `false` karo. Vlog aur event ki clips ka hilna bhi kam kiya jata hai (`steady`). Apna order chahiye to file ke naam 1, 2, 3 se shuru karo.
Intro Drive ke EVV folder ki `EVV Intro.mp4` se aata hai: naya intro chahiye to wahi file badal do. Iske alawa: har tyohaar par subah 9 baje ek wish Short, aur Budh + Shanivaar 4 PM par ek "3 tips" Short. Inki tareekhein, lines aur tips `special.json` me hain.
Sirf Run workflow wale test Private rehte hain. Pehle dekhna ho to `config.json` me `review_days` badha do.

## Setup (ek hi baar, sab NAYE Gmail se)

Key, token ya password kabhi chat, code ya sheet me mat likhna. Sirf GitHub Secrets me.
Chrome me naya profile banao aur usme sirf naya Gmail login karo, taaki purana account beech me na aaye.

### 1. Drive
Naye Gmail ki Drive me folder banao `EVV`. Uske andar 3 folder: `Vlogs`, `Events`, `Gaming`.
`EVV` folder kholo aur address bar ka poora link copy karo. Ye `DRIVE_FOLDER_ID` hai.

### 2. GitHub
1. Naye Gmail se https://github.com par account banao, phir **public** repo: `evv-auto-videos`.
2. "uploading an existing file" > zip kholkar andar ki **saari files aur folder** (`.github` aur `assets` bhi) drag karo > Commit.

### 3. Google Cloud -> `YT_CLIENT_ID`, `YT_CLIENT_SECRET`
1. https://console.cloud.google.com/projectcreate > project `evv-videos`. Aage upar yahi project chuna ho.
2. Ye dono Enable karo: https://console.cloud.google.com/apis/library/youtube.googleapis.com aur https://console.cloud.google.com/apis/library/drive.googleapis.com
3. https://console.cloud.google.com/auth/overview > Get started > App name `EVV videos`, Audience **External**.
4. Branding me home page aur privacy policy (`PRIVACY.md`) ka link daalo, phir Audience > **Publish app** (In production). Testing me token 7 din me band ho jata hai.
5. Clients > Create client > **Web application** > redirect URI `https://developers.google.com/oauthplayground` > Create. ID aur Secret copy karo.

### 4. Do token -> `YT_REFRESH_TOKEN`, `DRIVE_REFRESH_TOKEN`
https://developers.google.com/oauthplayground > gear icon > "Use your own OAuth credentials" > ID aur Secret daalo. Phir do baar:

| | Scope | Login kis Gmail se |
|---|---|---|
| `YT_REFRESH_TOKEN` | `https://www.googleapis.com/auth/youtube` | **Jis Gmail me Empty Vloggers & Vlogs channel hai**, phir wahi channel chuno |
| `DRIVE_REFRESH_TOKEN` | `https://www.googleapis.com/auth/drive.readonly` | Naya Gmail (jisme EVV folder hai) |

Har baar: scope left ke box me likho > Authorize APIs > login > "Google hasn't verified this app" aaye to Advanced > Go to EVV videos > Allow > "Exchange authorization code for tokens" > **Refresh token** copy karo.
YouTube wala token channel ke malik Gmail se hi banega. Ye sirf upload ki permission hai, baaki sab naye Gmail par rehta hai.

### 5. Gemini -> `GEMINI_API_KEY`
https://aistudio.google.com/apikey > Create API key > project `evv-videos`. Billing on mat karna.
Title likhne ke liye video ke kuch frames aur boli hui baat Gemini ko jaati hai.

### 6. Secrets
Repo > Settings > Secrets and variables > Actions > New repository secret. Ye 6 banao:
`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`, `DRIVE_REFRESH_TOKEN`, `DRIVE_FOLDER_ID`, `GEMINI_API_KEY`

### 7. Test
`Events` me ek clip daalo, 20 minute ruko. Phir Actions > EVV videos > Run workflow > `short`.
Video channel par **Private** aayegi. Theek lage to kuch aur nahi karna, system chalu hai.

## Roz ka use
- Ek vlog ki kai clips: `Vlogs` me us jagah ke naam ka folder banao (jaise `Qutub Minar vlog`) aur clips usme daalo.
- File ya folder ka naam sahi rakho. Title usi se banta hai.
- Folder me clips poori upload hone ke 90 minute baad kaam shuru hota hai, akeli file me 20 minute.
- Ek recording 9 GB se chhoti ho. Video ban jaane ke baad Drive se hata sakte ho (vlog ke dono Shorts aur gaming ke teeno Shorts aane ke baad).
- Cricket match, movie aur film songs mat daalo. Naam me aise shabd ho to system chhod deta hai, par gaana sunkar nahi pehchanta.

## Playlists
Har Public video apne aap sahi playlist me jati hai (rule: `playlists.json`). Kisi naye topic ki 3 Public videos ho jayein to uski playlist khud banti hai. Jo video aap playlist se hata do, wo dobara nahi judti.

## Badalna ho to: `config.json`
`"paused": true` = band. `review_days` = Private wale din. `short_times` = roz ke Shorts ke time (jitne time, utne Shorts). `long_time` = Sunday ke full vlog ka time. `short_seconds` = Short ki lambai.

Kya upload hua: `LOG.md`. Music: YouTube Audio Library. Font: Baloo 2 (OFL).
