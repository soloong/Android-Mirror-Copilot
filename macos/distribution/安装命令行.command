#!/bin/zsh
set -eu
for root in "$HOME/Applications" /Applications; do
    cli="$root/Mirror Copilot for Android.app/Contents/Resources/Mirror/cli.command"
    if [[ -x "$cli" ]]; then
        mkdir -p "$HOME/.local/bin"
        link="$HOME/.local/bin/android-copilot"
        if [[ -L "$link" && "$(readlink "$link")" == "$cli" ]]; then
            echo "已安装 $link"
        else
            ln -s "$cli" "$link"
        fi
        echo "已就绪。运行 $link windows 查看窗口。"
        echo '如需直接输入 android-copilot，请将 ~/.local/bin 加入 PATH。'
        exit 0
    fi
done
echo "请先将 Mirror Copilot for Android 2.0.0 或更新版本安装到应用程序文件夹。"
exit 1
