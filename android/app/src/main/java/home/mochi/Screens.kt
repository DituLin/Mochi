package home.mochi

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.*
import androidx.compose.ui.unit.*

private val Glass=Color.White.copy(.07f)
private val Line=Color.White.copy(.10f)

@Composable
fun MochiApp(a: MainActivity) {
    MaterialTheme(colorScheme=darkColorScheme(primary=Lilac, onPrimary=Ink, background=Ink, onSurface=Pearl, surface=Ink)) {
        BackHandler(a.page!=Screen.Home) { a.show(Screen.Home) }
        Box(Modifier.fillMaxSize().background(Ink)) {
            Sky()
            Box(Modifier.safeDrawingPadding().fillMaxSize()) {
                when(a.page) {
                    Screen.Home -> Home(a)
                    Screen.Chat -> Chat(a)
                    Screen.Settings -> Settings(a)
                }
            }
        }
    }
}

@Composable
private fun Orb(icon: String, label: String, big: Boolean=false, hold:(()->Unit)?=null, tap:()->Unit) {
    val d=if(big) 76.dp else 52.dp
    val bg=if(big) Brush.linearGradient(listOf(Color(0xFFE8E2FF),Color(0xFFAA9BFE))) else Brush.linearGradient(listOf(Glass,Glass))
    Box(Modifier.size(d).clip(CircleShape).background(bg).border(1.dp,Line,CircleShape)
        .semantics { contentDescription=label }.combinedClickable(onClick=tap,onLongClick=hold),contentAlignment=Alignment.Center) {
        Glyph(icon,if(big) Ink else Pearl,Modifier.size(if(big) 31.dp else 23.dp))
    }
}

@Composable
private fun Status(a:MainActivity) {
    val status=when { a.online->"已连接"; !a.bridge.paired->"待配对"; else->"连接中" }
    Row(Modifier.clip(CircleShape).background(Glass).clickable { a.show(Screen.Settings) }
        .padding(horizontal=13.dp,vertical=8.dp),verticalAlignment=Alignment.CenterVertically) {
        Box(Modifier.size(7.dp).background(if(a.online) Mint else Color(0xFFF5CA92),CircleShape))
        Spacer(Modifier.width(7.dp))
        Text(status,color=Pearl,fontSize=13.sp)
    }
}

@Composable
private fun Home(a: MainActivity) {
    Column(Modifier.fillMaxSize().padding(horizontal=22.dp,vertical=8.dp).alpha(if(a.sleepy) .57f else 1f)) {
        Row(verticalAlignment=Alignment.CenterVertically) {
            Glyph("star",Lilac,Modifier.size(25.dp))
            Text("Mochi",color=Pearl,fontSize=22.sp,fontWeight=FontWeight.Bold,letterSpacing=(-.6).sp,modifier=Modifier.padding(start=7.dp))
            Spacer(Modifier.weight(1f))
            Status(a)
            Box(Modifier.padding(start=8.dp).size(44.dp).clip(CircleShape).semantics { contentDescription="设置" }
                .clickable { a.show(Screen.Settings) },contentAlignment=Alignment.Center) {
                Glyph("settings",Muted,Modifier.size(24.dp))
            }
        }
        BoxWithConstraints(Modifier.fillMaxWidth().weight(1f)) {
            val wide = maxWidth > maxHeight
            val spirit = @Composable { m:Modifier ->
                Spirit(m.semantics { contentDescription="小墨" }.combinedClickable(
                    interactionSource=null,indication=null,onClick=a::mic,onLongClick=a::muteMic),
                    a.phase,a.sleepy,a.peach)
            }
            if(wide) Row(Modifier.fillMaxSize(),verticalAlignment=Alignment.CenterVertically) {
                spirit(Modifier.weight(1f).fillMaxHeight())
                Column(Modifier.weight(1f),horizontalAlignment=Alignment.CenterHorizontally) {
                    Greeting(a)
                    Spacer(Modifier.height(24.dp))
                    Dock(a)
                }
            } else Column(Modifier.fillMaxSize(),horizontalAlignment=Alignment.CenterHorizontally) {
                Spacer(Modifier.weight(.55f))
                spirit(Modifier.fillMaxWidth().weight(4f))
                Greeting(a)
                Spacer(Modifier.weight(1.1f))
                Dock(a)
                Spacer(Modifier.weight(.45f))
            }
        }
    }
}

@Composable
private fun Greeting(a: MainActivity) {
    val headline=when {
        a.sleepy -> "小墨在休息"
        a.phase!=Phase.Rest -> a.phase.title
        a.caption.isNotBlank() -> "小墨"
        else -> "你好，我是小墨"
    }
    val hint=when {
        a.error.isNotEmpty()->a.error
        a.caption.isNotEmpty()->a.caption
        !a.bridge.paired->"轻触小墨，连接家里的 Mac"
        !a.online->"正在重新连接家里的 Mac"
        a.phase==Phase.Listening->if(a.listening) "说点什么吧" else "正在准备离线识别…"
        a.wake && a.listening->"说「你好小墨」唤醒我"
        a.wake->"正在准备离线唤醒…"
        else->"点一下麦克风，和我聊聊"
    }
    Text(headline,fontSize=27.sp,color=Pearl,fontWeight=FontWeight.SemiBold,letterSpacing=1.sp)
    Text(hint,Modifier.padding(top=12.dp).clickable { a.show(if(a.bridge.paired) Screen.Chat else Screen.Settings) },
        color=if(a.error.isEmpty()) Muted else Color(0xFFFFBCB5),fontSize=16.sp,lineHeight=25.sp,maxLines=3,overflow=TextOverflow.Ellipsis,textAlign=TextAlign.Center)
}

@Composable
private fun Dock(a: MainActivity) {
    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(27.dp)) {
        Orb("chat","文字会话") { a.show(Screen.Chat) }
        Box(Modifier.size(98.dp).background(Lilac.copy(.08f),CircleShape).border(1.dp,Lilac.copy(.14f),CircleShape),contentAlignment=Alignment.Center) {
            val icon=when(a.phase) {Phase.Listening->"stop"; Phase.Speaking->"stop"; else->"mic"}
            Orb(icon,"语音对话",true,a::muteMic,a::mic)
        }
        Orb(if(a.sound) "sound" else "silent",if(a.sound) "关闭朗读" else "开启朗读") { a.sound=!a.sound; a.save() }
    }
}

@Composable
private fun Top(a: MainActivity,title:String) {
    Row(Modifier.fillMaxWidth().padding(vertical=12.dp),verticalAlignment=Alignment.CenterVertically) {
        Box(Modifier.size(44.dp).clip(CircleShape).semantics { contentDescription="返回" }.clickable { a.show(Screen.Home) },contentAlignment=Alignment.Center) {
            Glyph("back",Pearl,Modifier.size(24.dp))
        }
        Text(title,Modifier.weight(1f).padding(start=8.dp),fontSize=22.sp,fontWeight=FontWeight.SemiBold,color=Pearl)
        if(a.page==Screen.Chat) Status(a)
    }
}

@Composable
private fun Chat(a: MainActivity) {
    var text by remember { mutableStateOf("") }
    val list=rememberLazyListState()
    Column(Modifier.fillMaxSize().padding(horizontal=18.dp)) {
        Top(a,"小墨")
        if (a.messages.isEmpty() && a.pending==null) {
            Column(Modifier.fillMaxWidth().weight(1f),verticalArrangement=Arrangement.Center,horizontalAlignment=Alignment.CenterHorizontally) {
                Spirit(Modifier.size(170.dp),Phase.Rest,false,a.peach)
                Text("家庭会话",color=Pearl,fontSize=20.sp,fontWeight=FontWeight.Bold)
                Text("家人共享这一段对话",Modifier.padding(top=8.dp),color=Muted,fontSize=14.sp)
                if(!a.bridge.paired) Button({a.show(Screen.Settings)},Modifier.padding(top=24.dp)) { Text("连接 Mac") }
            }
        } else {
            LazyColumn(Modifier.weight(1f).fillMaxWidth(),state=list,verticalArrangement=Arrangement.spacedBy(14.dp),contentPadding=PaddingValues(vertical=16.dp)) {
                items(a.messages) { Bubble(it) }
                a.pending?.let { item { Bubble(Message(true,it.text)) } }
                if (a.phase==Phase.Thinking) item { Text("小墨正在思考…",color=Lilac) }
            }
            LaunchedEffect(a.messages.size,a.phase) {
                val count=a.messages.size+(if(a.pending!=null) 1 else 0)+(if(a.phase==Phase.Thinking) 1 else 0)
                if(count>0) list.scrollToItem(count-1)
            }
        }
        if(a.error.isNotEmpty()) Text(a.error,color=Color(0xFFFFBEAB),fontSize=14.sp)
        if(a.pending!=null && a.phase!=Phase.Thinking) {
            Row {
                TextButton({a.send(a.pending?.text.orEmpty())}) { Text("重试原消息") }
                TextButton(a::discardPending) { Text("放弃重试") }
            }
        }
        Row(Modifier.padding(vertical=12.dp),verticalAlignment=Alignment.CenterVertically) {
            OutlinedTextField(text,{if(it.length<=4096) text=it},Modifier.weight(1f),shape=RoundedCornerShape(26.dp),
                placeholder={Text("和小墨说点什么…",color=Muted)},maxLines=4)
            Spacer(Modifier.width(10.dp))
            Orb("send","发送") {
                if(text.isNotBlank() && a.pending==null && a.phase!=Phase.Thinking) {
                    a.send(text)
                    if(a.bridge.paired) text=""
                }
            }
        }
    }
}

@Composable
private fun Bubble(m:Message) {
    Box(Modifier.fillMaxWidth(),contentAlignment=if(m.user) Alignment.CenterEnd else Alignment.CenterStart) {
        Text(m.text,Modifier.widthIn(max=315.dp).clip(RoundedCornerShape(20.dp,20.dp,if(m.user) 5.dp else 20.dp,if(m.user) 20.dp else 5.dp))
            .background(if(m.user) Lilac else Glass).padding(horizontal=16.dp,vertical=12.dp),color=if(m.user) Ink else Pearl,fontSize=16.sp,lineHeight=25.sp)
    }
}

@Composable
private fun Option(title:String, subtitle:String, value:Boolean, enabled:Boolean=true, change:()->Unit) {
    Row(Modifier.fillMaxWidth().padding(vertical=10.dp),verticalAlignment=Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(end=12.dp)) {
            Text(title,fontSize=16.sp,color=Pearl,fontWeight=FontWeight.Medium)
            Text(subtitle,fontSize=13.sp,color=Muted,lineHeight=19.sp,modifier=Modifier.padding(top=4.dp))
        }
        Switch(value,{ change() },enabled=enabled)
    }
}

@Composable
private fun Settings(a:MainActivity) {
    var host by remember { mutableStateOf(a.bridge.address) }
    var code by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().padding(horizontal=23.dp)) {
        Top(a,"设置")
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom=30.dp)) {
            Text("家庭服务",color=Lilac,fontWeight=FontWeight.Bold,modifier=Modifier.padding(vertical=10.dp))
            Text(if(a.online) "已配对 · "+a.bridge.address else "同一 Wi-Fi 下直接连接，配对码仅使用一次。",color=Muted,fontSize=14.sp)
            OutlinedTextField(host,{host=it},Modifier.fillMaxWidth().padding(top=12.dp),singleLine=true,shape=RoundedCornerShape(16.dp),
                label={Text("Mac 地址")},placeholder={Text("名称.local 或 IP:端口")})
            OutlinedTextField(code,{code=it},Modifier.fillMaxWidth().padding(top=8.dp),singleLine=true,shape=RoundedCornerShape(16.dp),
                label={Text("配对码")})
            if(a.error.isNotEmpty()) Text(a.error,color=Color(0xFFFFBCAB),fontSize=14.sp)
            Button({a.pair(host,code)},Modifier.fillMaxWidth().padding(vertical=15.dp).height(48.dp),
                enabled=!a.pairing && a.phase!=Phase.Thinking && a.pending==null && code.isNotBlank() && host.isNotBlank()) {
                Text(if(a.pairing) "正在配对…" else if(a.bridge.paired) "重新配对" else "配对并连接")
            }
            HorizontalDivider(color=Line)
            Option("内置 Tailscale",a.tailStatus.ifBlank { "可选，外出时连接家里的 Mac" },a.tailOn) {
                a.configureNetwork(!a.tailOn)
            }
            if(a.bridge.paired) {
                OutlinedTextField(a.tailHost,{a.tailHost=it},Modifier.fillMaxWidth().padding(bottom=14.dp),
                    singleLine=true,enabled=!a.tailOn,shape=RoundedCornerShape(16.dp),
                    label={Text("Tailscale 地址（可选）")},placeholder={Text("100.x.x.x 或完整的 ts.net 域名")})
            }
            if(a.login.isNotEmpty()) TextButton({
                runCatching { a.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,android.net.Uri.parse(a.login))) }
                    .onFailure { a.tailStatus="请安装浏览器后重试" }
            }) { Text("登录 Tailscale") }
            HorizontalDivider(color=Line)
            Text("语音与陪伴",color=Lilac,fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=20.dp,bottom=5.dp))
            Option("你好小墨","也可说「小墨小墨」或 Hey Mochi，长按小墨可静音",a.wake,change=a::toggleWake)
            Text("对话转写",color=Lilac,fontWeight=FontWeight.Bold)
            val current=activeAsr(a.engine,a.macAllowed,a.cloudAllowed)
            for ((mode,title,note) in listOf(
                Triple(Asr.MAC,"家庭服务器",if(a.macAllowed) "Mac 本地 Qwen3-ASR，录音只发给家庭服务" else "Mac 转写未连接"),
                Triple(Asr.PHONE,"手机离线","SenseVoice，录音留在手机上"),
                Triple(Asr.CLOUD,"OpenAI 云端",if(a.cloudAllowed) "主动对话录音经 Mac 上传，按量付费" else "Mac 未开放云端转写")
            )) {
                val enabled=activeAsr(mode,a.macAllowed,a.cloudAllowed)==mode
                Row(Modifier.fillMaxWidth().clickable(enabled=enabled){ a.engine=mode; a.save() }.padding(vertical=10.dp),
                    verticalAlignment=Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(title,color=if(enabled) Pearl else Muted)
                        Text(note,color=Muted,fontSize=13.sp)
                    }
                    RadioButton(current==mode,{ a.engine=mode; a.save() },enabled=enabled)
                }
            }
            Option("语音朗读","使用 Mac 本地中文声音",a.sound) { a.sound=!a.sound; a.save() }
            Option("充电常亮","闲置时小墨会打盹",a.alwaysOn) { a.alwaysOn=!a.alwaysOn; a.save() }
            Option("蜜桃色","为小墨换一套颜色",a.peach) { a.peach=!a.peach; a.save() }
            Text("唤醒词始终在手机上识别。发出的文字由家庭服务处理，普通对话会使用 Hermes 配置的模型。",color=Muted,fontSize=13.sp,lineHeight=21.sp,modifier=Modifier.padding(top=15.dp))
        }
    }
}
