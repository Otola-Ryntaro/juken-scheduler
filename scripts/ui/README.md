# 画面のスタイルとアイコン

通常のビルドは Python のみで実行できます。同梱の CSS と SVG は HTML に埋め込まれ、閲覧時の外部通信は不要です。

Tailwind のクラスを追加・変更したら、このディレクトリで次を実行し、生成した `utilities.min.css` をコミットします。

```sh
npm ci
npm run build
cd ../..
python3 scripts/build.py
```

CSS の入力は `input.css`、クラスの抽出対象は `scripts/build.py` です。クラス名は文字列の連結で組み立てず、完全な名前で指定してください。

アイコンは lucide-static 0.460.0 の使用分を `scripts/build.py` の HTML テンプレート内の SVG として同梱しています。ライセンス表示は生成した HTML にも含めています。
