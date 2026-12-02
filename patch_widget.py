import sys

with open('frontend/components/voice_interview_widget/index.html', encoding='utf-8') as f:
    content = f.read()

old_block = (
    '    } else if (window.speechSynthesis && args.question_text) {\n'
    '      $("speakingHint").textContent = "Speaking question via browser voice...";\n'
    '      const utter = new SpeechSynthesisUtterance(args.question_text);\n'
    '      utter.lang = args.language === "Hindi" ? "hi-IN" : "en-US";\n'
    '      utter.onend = () => { if (state === "SPEAKING" && !args.is_paused) startCountdownStep(); };\n'
    '      utter.onerror = () => { if (state === "SPEAKING" && !args.is_paused) startCountdownStep(); };\n'
    '      window.speechSynthesis.speak(utter);\n'
    '      setTimeout(() => { if (state === "SPEAKING" && !window.speechSynthesis.speaking && !args.is_paused) startCountdownStep(); }, 2500);'
)

new_block = (
    '    } else if (window.speechSynthesis && args.question_text) {\n'
    '      $("speakingHint").textContent = "Speaking question via browser voice...";\n'
    '      const utter = new SpeechSynthesisUtterance(args.question_text);\n'
    '      // Apply user voice customization settings passed from Python\n'
    '      utter.lang = args.lang_code || (args.language === "Hindi" ? "hi-IN" : "en-US");\n'
    '      utter.rate = typeof args.speaking_speed === "number" ? Math.max(0.5, Math.min(2.0, args.speaking_speed)) : 1.0;\n'
    '      const rawPitch = typeof args.pitch === "number" ? args.pitch : 0;\n'
    '      utter.pitch = Math.max(0, Math.min(2, 1.0 + rawPitch / 20.0));\n'
    '      // Try to match a browser voice by hint or lang\n'
    '      const trySetVoice = () => {\n'
    '        const voices = window.speechSynthesis.getVoices();\n'
    '        const hint = (args.voice_name_hint || "").toLowerCase();\n'
    '        const matched = voices.find(v =>\n'
    '          (hint && v.name.toLowerCase().includes(hint)) || v.lang === utter.lang\n'
    '        );\n'
    '        if (matched) utter.voice = matched;\n'
    '      };\n'
    '      if (window.speechSynthesis.getVoices().length > 0) { trySetVoice(); }\n'
    '      else { window.speechSynthesis.onvoiceschanged = trySetVoice; }\n'
    '      utter.onend = () => { if (state === "SPEAKING" && !args.is_paused) startCountdownStep(); };\n'
    '      utter.onerror = () => { if (state === "SPEAKING" && !args.is_paused) startCountdownStep(); };\n'
    '      window.speechSynthesis.speak(utter);\n'
    '      setTimeout(() => { if (state === "SPEAKING" && !window.speechSynthesis.speaking && !args.is_paused) startCountdownStep(); }, 2500);'
)

if old_block in content:
    content = content.replace(old_block, new_block, 1)
    with open('frontend/components/voice_interview_widget/index.html', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Patched OK')
else:
    print('NOT FOUND')
    # Print actual chars around the target area
    idx = content.find('else if (window.speechSynthesis')
    if idx >= 0:
        print(repr(content[idx-10:idx+200]))
    sys.exit(1)
