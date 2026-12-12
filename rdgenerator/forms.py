from django import forms
from PIL import Image

class GenerateForm(forms.Form):
    sh_secret_field = forms.CharField(required=False)
    #Platform
    platform = forms.ChoiceField(choices=[('windows','Windows 64Bit'),('windows-x86','Windows 32Bit'),('linux','Linux'),('android','Android'),('macos','macOS')], initial='windows')
    version = forms.ChoiceField(choices=[('master','nightly'),('1.5.5','1.5.5'),('1.5.4','1.5.4'),('1.5.1','1.5.1'),('1.4.9','1.4.9'),('1.4.8','1.4.8'),('1.4.7','1.4.7'),('1.4.6','1.4.6'),('1.4.5','1.4.5'),('1.4.4','1.4.4'),('1.4.3','1.4.3'),('1.4.2','1.4.2'),('1.4.1','1.4.1'),('1.4.0','1.4.0')], initial='1.5.5')
    help_text="'master' 为开发版（nightly 构建），功能最新但可能不够稳定"
    delayFix = forms.BooleanField(initial=True, required=False)

    #General
    exename = forms.CharField(label="配置文件名（用于生成的 exe/安装包）", required=True)
    appname = forms.CharField(label="自定义应用名称", required=False)
    direction = forms.ChoiceField(widget=forms.RadioSelect, choices=[
        ('incoming', '仅接受连接'),
        ('outgoing', '仅主动连接'),
        ('both', '双向')
    ], initial='both')
    installation = forms.ChoiceField(label="禁用安装", choices=[
        ('installationY', '否，允许安装'),
        ('installationN', '是，禁止安装')
    ], initial='installationY')
    #Settings page content for an incoming-only ("仅接受连接") build
    incomingSettings = forms.ChoiceField(label="仅被控版本的设置页", choices=[
        ('default', '官方行为（隐藏「显示」页与出站相关选项）'),
        ('full', '显示全部设置项（含新版本特性，只隐藏「控制他人」入口）')
    ], initial='default', required=False)
    settings = forms.ChoiceField(label="禁用设置", choices=[
        ('settingsY', '否，允许修改设置'),
        ('settingsN', '是，禁止修改设置')
    ], initial='settingsY')
    androidappid = forms.CharField(label="自定义安卓包名（替换 com.carriez.flutter_hbb）", required=False)
    #Android touch mode gestures (Android builds only)
    androidTouchGesture = forms.ChoiceField(label="安卓触屏模式手势", choices=[
        ('default', '默认（官方手势）'),
        ('canvasPan', '画布平移 + 长按手势（0.3 秒拖动 / 0.8 秒右键）+ 双指滚轮'),
    ], initial='default')
    #Android encoder fallback for the controlled device (Android builds only)
    androidEncoderFallback = forms.ChoiceField(label="安卓编码器回退", choices=[
        ('default', '默认（官方行为）'),
        ('swH264', '用软件 H.264 MediaCodec（OMX.google.h264.encoder）替代 VP8'),
    ], initial='default')
    #Keep the native capture resolution on the controlled device (Android builds only).
    #The field name and the 'skipProfile' value are kept for compatibility with the
    #secrets path; the option no longer patches ffmpeg.
    androidMediaCodecProfile = forms.ChoiceField(label="安卓原生采集分辨率", choices=[
        ('default', '默认（官方行为：软件编码器按半分辨率采集）'),
        ('skipProfile', '保持原生分辨率（不缩放，修复画面模糊）'),
    ], initial='default')

    #Custom Server
    serverIP = forms.CharField(label="服务器地址", required=False)
    apiServer = forms.CharField(label="API 服务器", required=False)
    key = forms.CharField(label="密钥", required=False)
    urlLink = forms.CharField(label="自定义链接域名", required=False)
    downloadLink = forms.CharField(label="自定义新版本下载地址", required=False)

    #Auto update (self-hosted)
    app_version = forms.CharField(
        label="自定义版本号（留空则用所选版本 tag 原样构建）", required=False,
        help_text="写入 Cargo.toml 的 package.version，不会切换 git tag。用于同一 tag 下反复出包做小版本升级，"
                  "例如 1.5.1+1、1.5.1+2 —— 带 + 的构建号会被客户端按数值比较（需同时开启自动更新检查）。"
                  "注意：Windows MSI 要求纯数字四段版本，个别情况下带 + 会让 MSI 打包失败，遇到可改用 1.5.2 这类整版号。")
    updateUrl = forms.CharField(
        label="自动更新检查地址", required=False,
        help_text="客户端向这个地址 POST 取最新版本；留空且填了公钥时，自动用「自定义新版本下载地址」+ /api/version/latest 拼接。"
                  "自建 rustdesk-api 一般填 https://你的域名/api/version/latest。")
    updatePublicKey = forms.CharField(
        label="自动更新签名公钥（ed25519 base64/hex，留空则只改地址不校验）", required=False,
        help_text="1.5.x 客户端会下载 rustdesk-update.json 与 .sig 并用这把公钥验签；把它编译进客户端的 TRUSTED_UPDATE_KEYS。"
                  "1.4.x 没有签名校验，只填检查地址即可。")

    # 构建完成后自动发布到自建 rustdesk-api（配合上面的自动更新检查地址）
    releaseApiUrl = forms.CharField(
        label="API 后台地址（构建完成后自动上传产物）", required=False,
        help_text="例如 https://rd.siss.run。填了这项和发布令牌后，每次构建结束会把安装包自动传到后台并发布为新版本，"
                  "客户端即可通过上面的「自动更新检查地址」检查到更新。留空则只生成 GitHub Release。")
    releaseToken = forms.CharField(
        label="发布令牌（rustdesk-api release.token）", required=False,
        widget=forms.PasswordInput(render_value=True),
        help_text="对应服务端 conf/config.yaml 里 release.token，与后台管理员账号无关。")
    releaseLatest = forms.BooleanField(
        label="构建完成后立即设为最新版本", required=False, initial=True,
        help_text="关闭时只上传并发布版本，需要到后台手动点「设为最新」客户端才会升级。")

    compname = forms.CharField(label="公司名称",required=False)

    #Visual
    iconfile = forms.FileField(label="自定义应用图标（.png 格式）", required=False, widget=forms.FileInput(attrs={'accept': 'image/png'}))
    logofile = forms.FileField(label="自定义应用 Logo（.png 格式）", required=False, widget=forms.FileInput(attrs={'accept': 'image/png'}))
    privacyfile = forms.FileField(label="自定义隐私屏图片（.png 格式）", required=False, widget=forms.FileInput(attrs={'accept': 'image/png'}))
    iconbase64 = forms.CharField(required=False)
    logobase64 = forms.CharField(required=False)
    privacybase64 = forms.CharField(required=False)
    theme = forms.ChoiceField(choices=[
        ('light', '浅色'),
        ('dark', '深色'),
        ('system', '跟随系统')
    ], initial='system')
    themeDorO = forms.ChoiceField(choices=[('default', '默认'),('override', '强制')], initial='default')

    #Security
    passApproveMode = forms.ChoiceField(choices=[('password','通过密码接受会话'),('click','通过点击接受会话'),('password-click','两种方式皆可')],initial='password-click')
    permanentPassword = forms.CharField(widget=forms.PasswordInput(), required=False)
    #runasadmin = forms.ChoiceField(choices=[('false','No'),('true','Yes')], initial='false')
    denyLan = forms.BooleanField(initial=False, required=False)
    enableDirectIP = forms.BooleanField(initial=False, required=False)
    #ipWhitelist = forms.BooleanField(initial=False, required=False)
    autoClose = forms.BooleanField(initial=False, required=False)

    #Permissions
    permissionsDorO = forms.ChoiceField(choices=[('default', '默认'),('override', '强制')], initial='default')
    permissionsType = forms.ChoiceField(choices=[('custom', '自定义'),('full', '完全访问'),('view','仅屏幕共享')], initial='custom')
    enableKeyboard =  forms.BooleanField(initial=True, required=False)
    enableClipboard = forms.BooleanField(initial=True, required=False)
    enableFileTransfer = forms.BooleanField(initial=True, required=False)
    enableAudio = forms.BooleanField(initial=True, required=False)
    enableTCP = forms.BooleanField(initial=True, required=False)
    enableRemoteRestart = forms.BooleanField(initial=True, required=False)
    enableRecording = forms.BooleanField(initial=True, required=False)
    enableBlockingInput = forms.BooleanField(initial=True, required=False)
    enableRemoteModi = forms.BooleanField(initial=False, required=False)
    hidecm = forms.BooleanField(initial=False, required=False)
    enablePrinter = forms.BooleanField(initial=True, required=False)
    enableCamera = forms.BooleanField(initial=True, required=False)
    enableTerminal = forms.BooleanField(initial=True, required=False)

    #Other
    removeWallpaper = forms.BooleanField(initial=True, required=False)

    defaultManual = forms.CharField(widget=forms.Textarea, required=False)
    overrideManual = forms.CharField(widget=forms.Textarea, required=False)

    #custom added features
    cycleMonitor = forms.BooleanField(initial=False, required=False)
    xOffline = forms.BooleanField(initial=False, required=False)
    removeNewVersionNotif = forms.BooleanField(initial=False, required=False)
    singleTagSelect = forms.BooleanField(initial=False, required=False)

    def clean_iconfile(self):
        print("checking icon")
        image = self.cleaned_data['iconfile']
        if image:
            try:
                # Open the image using Pillow
                img = Image.open(image)

                # Check if the image is a PNG (optional, but good practice)
                if img.format != 'PNG':
                    raise forms.ValidationError("只允许上传 PNG 图片。")

                # Get image dimensions
                width, height = img.size

                # Check for square dimensions
                if width != height:
                    raise forms.ValidationError("自定义应用图标必须是正方形。")
                
                return image
            except OSError:  # Handle cases where the uploaded file is not a valid image
                raise forms.ValidationError("图标文件无效。")
            except Exception as e: # Catch any other image processing errors
                raise forms.ValidationError(f"处理图标时出错：{e}")
