# Moonlight AI Creator (локал видео студия)

Google Flow ИШЛАТИЛМАЙДИ. Ҳамма нарса компьютернинг ўзида: FFmpeg + ImageMagick + Python.
Кредит сарфламайди, API чақирмайди, ҳеч нарсани ижтимоий тармоққа жойламайди.

    python creator/studio.py capabilities
    python creator/studio.py estimate --kind cartoon2d --seconds 10 --voice-chars 120
    python creator/studio.py estimate --kind realistic --seconds 10 --ai-model minimax-h3 --ai-images 6
    python creator/studio.py cartoon --out real/content/out/ep1_robot_10s.mp4
    python creator/studio.py kenburns --image расм.png --seconds 6 --out out.mp4
    python creator/studio.py carousel --json slides.json --out-dir out_dir [--story]

Ҳолат: cartoon2d, kenburns, carousel/stories ишлайди. Remotion ўрнатилмаган (ўрнатиш рухсатингиз билан).
Ҳақиқий AI видео генерацияси мавжуд эмас (vidIQ'да 20 кредит, 8с видео камида 48).
