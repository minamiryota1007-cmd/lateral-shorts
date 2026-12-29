# フラッシュ暗算のクラウド投稿
GitHub Actions が毎日17時（日本時間）に動画を制作し、YouTubeで18時の公開を予約します。GitHub の定期実行は混雑で遅れる場合があります。18時を過ぎた場合は投稿を中止します。開始時刻は公開時刻の保証ではありません。

## スマホで行う初期設定
1. Google Cloud の同じプロジェクトで Google Auth Platform → クライアント → クライアントを作成 → **ウェブ アプリケーション** を選びます。承認済みリダイレクト URI に https://developers.google.com/oauthplayground を追加します。作成したクライアント ID とシークレットは安全に扱ってください。
2. https://developers.google.com/oauthplayground を開き、右上の歯車で **Use your own OAuth credentials** を選び、ウェブクライアントの ID とシークレットを入力します。Access type は Offline、Force prompt は Consent Screen にします。
3. Step 1 の入力欄に次の2つのスコープを空白区切りで入力し、Authorize APIs を押します。
   https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly
4. @zenly8550 のチャンネルを持つ Google アカウントで同意し、Step 2 の Exchange authorization code for tokens を押します。Refresh token を安全に控えます。
5. GitHub リポジトリの Settings → Secrets and variables → Actions → Secrets に YOUTUBE_CLIENT_ID、YOUTUBE_CLIENT_SECRET、YOUTUBE_REFRESH_TOKEN をそれぞれ登録します。値をチャット、コミット、ログに貼らないでください。
6. このシリーズは本人の指定により一般向け（子ども向けではない）として設定しています。対象視聴者が変わった場合は workflow の FLASH_MADE_FOR_KIDS を見直してください。
7. Actions → Flash Anzan YouTube で認証確認結果を確認します。手動では Run workflow → check でもチャンネル一致を確認できます。preview で動画を確認できます。どちらも投稿しません。
8. 自動投稿を始めるときだけ Variables に FLASH_AUTO_ENABLED=true を設定します。手動 publish はその日の18時前のみ投稿します。

この変更を既定ブランチに反映した後に設定してください。Google Auth Platform が Testing の外部アプリの場合、更新トークンは通常7日で失効します。長期運用前に公開状態と審査要件を確認し、必要なら再認証してください。

## 動画
8〜4級を日付ごとにランダムに選び、2問を生成します。級ごとの桁数・口数・速度は目安です。公式の級別基準があれば generate.py の LEVELS を調整してください。そろばん博士の画像は既存のキャラクター設定資料から切り出しています。投稿前にプレビューで確認してください。

## 運用
同日同タイトルの直近50件を照合し、重複時は中止します。通信失敗後は YouTube Studio で予約の有無を確認してください。定期タスク側からも投稿すると重複するため、クラウド運用開始時に旧タスクを停止してください。
