package home.mochi

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import kotlinx.coroutines.delay
import kotlin.math.*
import kotlin.random.Random

val Ink = Color(0xFF0C0D1D)
val Pearl = Color(0xFFF6F5FF)
val Muted = Color(0xFFAAAAC8)
val Lilac = Color(0xFFC6BBFF)
val Mint = Color(0xFF87EBCC)

@Composable
fun Sky() {
    val stars = remember { val r = Random(90); List(65) { Triple(r.nextFloat(),r.nextFloat(),r.nextFloat()) } }
    Canvas(Modifier.fillMaxSize()) {
        drawRect(Brush.verticalGradient(listOf(Color(0xFF101126), Color(0xFF191933), Ink)))
        drawRect(Brush.radialGradient(listOf(Color(0x503E366F), Color.Transparent), center, size.minDimension*.8f))
        stars.forEach { (x,y,a) -> drawCircle(Pearl.copy(alpha=.04f+.29f*a), (.35f+.65f*a).dp.toPx(), Offset(x*size.width,y*size.height)) }
    }
}

private fun DrawScope.shine(x: Float, y: Float, s: Float, color: Color) {
    translate(x,y) {
        val p = Path().apply {
            moveTo(0f,-s)
            quadraticTo(s*.12f,-s*.09f,s*.8f,0f)
            quadraticTo(s*.12f,s*.09f,0f,s)
            quadraticTo(-s*.12f,s*.09f,-s*.8f,0f)
            quadraticTo(-s*.12f,-s*.09f,0f,-s)
        }
        drawPath(p,color)
    }
}

@Composable
fun Spirit(modifier: Modifier, phase: Phase, sleepy: Boolean, peach: Boolean) {
    var t by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(sleepy) {
        val start = System.nanoTime()
        while (true) {
            t = (System.nanoTime()-start)/1e9f
            delay(if (sleepy) 125L else 33L)
        }
    }
    Canvas(modifier) {
        val s = size.minDimension / 360f
        val bob = sin(1.75f*t)
        val active = phase==Phase.Listening
        val tint = if (peach) Color(0xFFFFA1AB) else Color(0xFFACA0FF)
        translate(center.x,center.y) {
            scale(s, s, Offset.Zero) {
                drawCircle(Brush.radialGradient(listOf(tint.copy(.34f),tint.copy(.12f),Color.Transparent),Offset.Zero,183f),183f,Offset.Zero)
                for (i in 1..3) {
                    val radius = (91+i*19)+3*bob
                    drawOval(tint.copy(.06f+i*.024f),Offset(-radius,107-radius*.16f),Size(radius*2,radius*.32f),style=Stroke(.9f))
                }
                scale(1f,.17f,Offset(0f,107f)) {
                    drawCircle(Brush.radialGradient(listOf(tint.copy(.58f-.12f*bob),Color.Transparent),Offset(0f,107f),96f),96f,Offset(0f,107f))
                }
                shine(-126f,-54f-4*bob,9f+2*bob,Lilac)
                shine(114f,-94f+4*bob,11f-2*bob,Color(0xFFFFE4A7))
                shine(130f,-80f,4f,Pearl)
                shine(139f,36f+5*bob,6f+2*bob,Mint)
                drawCircle(Pearl.copy(.7f),2f,Offset(-106f,-82f))
                drawCircle(tint,2.5f,Offset(-130f,44f))
                translate(3*sin(t*.7f), -12f+7*bob) {
                    scale(1f-.014f*bob,1f+.016f*bob,Offset.Zero) {
                        val body = Path().apply {
                            moveTo(-100f,19f)
                            cubicTo(-97f,-28f,-67f,-77f,-16f,-77f)
                            cubicTo(8f,-79f,23f,-85f,28f,-96f)
                            cubicTo(31f,-102f,48f,-89f,43f,-70f)
                            cubicTo(79f,-58f,99f,-17f,101f,18f)
                            cubicTo(107f,63f,58f,78f,1f,78f)
                            cubicTo(-56f,78f,-107f,64f,-100f,19f)
                            close()
                        }
                        val edge = if(peach) Color(0xFFFFBCC4) else Color(0xFFC3BDF3)
                        val cream = if(peach) Color(0xFFFFF2E4) else Color(0xFFF6F4FF)
                        val fill = Brush.radialGradient(listOf(Color.White,cream,edge,tint),Offset(-17f,-34f),137f)
                        drawPath(body,fill)
                        drawPath(body,Pearl.copy(.75f),style=Stroke(1.5f))
                        for (side in listOf(-1,1)) {
                            val x=side*93f
                            val y=if(active) 0f else 26f+2*bob
                            rotate(side*(if(active) 35f else -34f),Offset(x,y)) {
                                drawOval(Brush.verticalGradient(listOf(cream,edge),y-17f,y+23f), Offset(x-14,y-20),Size(28f,40f))
                            }
                            val cheek=Offset(side*55f,21f)
                            scale(1f,.56f,cheek) {
                                drawCircle(Brush.radialGradient(listOf(Color(0xEEFF9EAD),Color.Transparent),cheek,18f),18f,cheek)
                            }
                            val eye = Offset(side*35f+if(phase==Phase.Thinking) 5f else sin(t*.9f)*1.8f,if(phase==Phase.Thinking) -10f else -2f)
                            val lid = if(sleepy) 0f else (abs(t%4.2f-3.8f)*9f).coerceIn(.02f,1f)
                            val dark = Color(0xFF25213E)
                            if(lid < .15f) {
                                drawArc(dark,15f,150f,false,eye-Offset(11f,4f),Size(22f,11f),style=Stroke(4.5f,cap=StrokeCap.Round))
                            } else scale(if(active) 1.12f else 1f,lid*(if(active) 1.15f else 1f),eye) {
                                drawOval(Brush.verticalGradient(listOf(Color(0xFF15142A),dark,Color(0xFF544B78)),eye.y-17,eye.y+19),eye-Offset(12f,18f),Size(24f,36f))
                                drawCircle(Color.White,4.3f,eye+Offset(-3f,-8f))
                                drawCircle(Lilac,1.8f,eye+Offset(4f,8f))
                            }
                        }
                        if (phase==Phase.Speaking) {
                            val h=7f+5*sin(16*t)
                            drawOval(Color(0xFF423756),Offset(-7f,15f-h/2),Size(14f,h))
                        } else drawArc(Color(0xFF49405D),16f,148f,false,Offset(-7f,9f),Size(14f,11f),style=Stroke(3.1f,cap=StrokeCap.Round))
                    }
                }
                if (active || phase==Phase.Thinking) {
                    for(i in -3..3) {
                        val h=if(active) 5f+abs(13*sin(9*t+i)) else 4f
                        val y=if(active) 0f else 3*sin(6*t+i)
                        drawRoundRect(Mint,Offset(i*9f-2,107f-h/2+y),Size(4f,h),CornerRadius(2f))
                    }
                }
            }
        }
    }
}

@Composable
fun Glyph(name: String, color: Color, modifier: Modifier) {
    Canvas(modifier) {
        scale(size.minDimension/24f,size.minDimension/24f,Offset.Zero) {
            val stroke = Stroke(1.7f,cap=StrokeCap.Round,join=StrokeJoin.Round)
            fun line(x:Float,y:Float,a:Float,b:Float)=drawLine(color,Offset(x,y),Offset(a,b),1.7f,StrokeCap.Round)
            when(name) {
                "star" -> { shine(10f,13f,11f,color);shine(19f,5f,4f,color) }
                "mic","mute" -> {
                    drawRoundRect(color,Offset(9f,2f),Size(6f,13f),CornerRadius(3f),style=stroke)
                    drawArc(color,0f,180f,false,Offset(5f,5f),Size(14f,13.5f),style=stroke)
                    line(12f,19f,12f,22f)
                    if(name=="mute") line(3f,3f,21f,21f)
                }
                "settings" -> {
                    drawCircle(color,3f,Offset(12f,12f),style=stroke)
                    drawCircle(color,7.7f,Offset(12f,12f),style=stroke)
                    repeat(8) { rotate(it*45f,Offset(12f,12f)){line(12f,2f,12f,4f)} }
                }
                "chat" -> {
                    drawPath(Path().apply {
                        moveTo(4f,20.5f);lineTo(5f,16f);cubicTo(-2f,6f,12f,-1f,19f,6f)
                        cubicTo(25f,13f,18f,21f,9f,19f);close()
                    },color,style=stroke)
                    for(i in 0..2) drawCircle(color,1f,Offset(8f+4*i,11.6f))
                }
                "back" -> {line(5f,12f,12f,5f);line(5f,12f,12f,19f);line(5f,12f,21f,12f)}
                "send" -> {line(5f,11f,12f,4f);line(12f,4f,19f,11f);line(12f,4f,12f,20f)}
                "stop" -> drawRoundRect(color,Offset(5f,5f),Size(14f,14f),CornerRadius(4f))
                "sound","silent" -> {
                    drawPath(Path().apply{moveTo(3f,9f);lineTo(7f,9f);lineTo(12f,5f);lineTo(12f,19f);lineTo(7f,15f);lineTo(3f,15f);close()},color,style=stroke)
                    if(name=="sound") for(r in listOf(5f,9f)) drawArc(color,-47f,94f,false,Offset(12f-r,12f-r),Size(2*r,2*r),style=stroke)
                    else {line(16f,10f,21f,15f);line(16f,15f,21f,10f)}
                }
            }
        }
    }
}
