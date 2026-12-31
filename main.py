#!/usr/bin/env python3
"""Sief team Discord voice bot.

Joins a voice channel, plays team-member voice replies (TTS), and can
record a short clip from the channel, transcribe it locally with the
bundled Whisper model, and post the transcript back to text chat.

The bot token is read from the DISCORD_BOT_TOKEN environment variable at
run time only. It is never stored in this file or the workspace.
"""
import asyncio
import os
import subprocess
import sys
import traceback
import wave
from pathlib import Path

import discord
from discord.ext import commands

voice_recv = None

for _opus_path in ("/usr/lib/x86_64-linux-gnu/libopus.so.0", "libopus.so.0", "libopus.so"):
    try:
        discord.opus.load_opus(_opus_path)
        print(f"opus loaded from {_opus_path}", flush=True)
        break
    except Exception as _e:
        print(f"opus load failed {_opus_path}: {_e!r}", flush=True)

TEAM = {
    "زعتر": "default",
    "يوسف": "avocado_v2:conor",
    "كريم": "avocado_v2:casper",
    "أحمد": "avocado_v2:chip",
    "مريم": "avocado_v2:MAI_01",
    "سارة": "avocado_v2:melody",
    "هدى": "avocado_v2:Lily",
    "نور": "avocado_v2:paloma",
    "عمر": "avocado_v2:ronan",
    "لارا": "avocado_v2:isabella",
}

WORK = Path(__file__).resolve().parent
RECORDINGS = WORK / "recordings"
RECORDINGS.mkdir(exist_ok=True)

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
bot = commands.Bot(command_prefix="!", intents=intents, proxy=os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY"))


def tts_mp3(member: str, text: str) -> Path:
    out = RECORDINGS / f"reply-{member}.mp3"
    voice = TEAM.get(member, "default")
    from gtts import gTTS
    gTTS(text=text, lang="ar").save(str(out))
    return out


def transcribe(wav_path: Path) -> str:
    model = next(Path.home().glob(
        "workspace/.hf/hub/models--Systran--faster-whisper-small/snapshots/*"))
    out_dir = RECORDINGS / f"tx-{wav_path.stem}"
    subprocess.run(
        [str(Path.home() / "workspace/.whisper-venv/bin/python"),
         "/opt/muse/assets/audio/transcribe_chunks.py",
         "--input", str(wav_path), "--model", str(model),
         "--output-dir", str(out_dir), "--language", "ar"],
        check=True, timeout=300,
    )
    return (out_dir / "transcript.txt").read_text(encoding="utf-8").strip()


@bot.event
async def on_ready():
    print(f"Team bot ready as {bot.user}", flush=True)
    for guild in bot.guilds:
        channel = discord.utils.get(guild.voice_channels, name="اجتماع")
        if channel is None:
            try:
                channel = await guild.create_voice_channel("اجتماع")
            except Exception as e:
                print("create channel failed", e, flush=True)
                channel = guild.voice_channels[0] if guild.voice_channels else None
        if channel and not guild.voice_client:
            try:
                vc = await channel.connect()
                for _ in range(20):
                    if vc.is_connected():
                        break
                    await asyncio.sleep(0.5)
                mp3 = await asyncio.to_thread(tts_mp3, "زعتر", "يا سيف، الفريق كله في قناة الاجتماع وسامعك. اختار مين يتكلم، أو قول الكل.")
                vc.play(discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(str(mp3)), volume=1.0))
                print("joined", channel.name, flush=True)
            except Exception as e:
                traceback.print_exc(); print("join failed", repr(e), flush=True)


@bot.command()
async def join(ctx):
    """!join — bot enters your voice channel."""
    if not ctx.author.voice:
        await ctx.send("ادخل قناة صوت الأول يا سيف، وبعدين اكتب !join")
        return
    channel = ctx.author.voice.channel
    if ctx.voice_client:
        await ctx.voice_client.move_to(channel)
    else:
        await channel.connect()
    await ctx.send(f"دخلت {channel.name}. الفريق سامعك يا سيف.")


@bot.command()
async def leave(ctx):
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("خرجت من قناة الصوت.")


@bot.command()
async def say(ctx, member: str, *, text: str):
    """!say يوسف <text> — speak as a team member in voice."""
    if member not in TEAM:
        await ctx.send("الأعضاء: " + "، ".join(TEAM))
        return
    if not ctx.voice_client:
        await ctx.send("اكتب !join الأول.")
        return
    mp3 = await asyncio.to_thread(tts_mp3, member, text)
    if ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await asyncio.sleep(0.5)
    ctx.voice_client.play(discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(str(mp3)), volume=1.0), after=lambda e: print("say done", repr(e), flush=True))
    await ctx.send(f"{member}: {text}")


@bot.command()
async def record(ctx, seconds: int = 15):
    """!record 15 — record the channel, transcribe, post transcript."""
    if voice_recv is None or not isinstance(
            ctx.voice_client, voice_recv.VoiceRecvClient):
        await ctx.send("التسجيل محتاج discord-ext-voice-recv.")
        return
    sink = voice_recv.WaveSink(str(RECORDINGS / "clip.wav"))
    ctx.voice_client.listen(sink)
    await ctx.send(f"بسجل {seconds} ثانية… اتكلم يا سيف.")
    await asyncio.sleep(seconds)
    ctx.voice_client.stop_listening()
    text = await asyncio.to_thread(transcribe, RECORDINGS / "clip.wav")
    await ctx.send(f"سمعتك بتقول:\n{text}")




if __name__ == "__main__":
    token = os.environ.get("DISCORD_BOT_TOKEN")
    if not token:
        sys.exit("DISCORD_BOT_TOKEN is not set")
    bot.run(token)
