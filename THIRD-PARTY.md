# Third-party software

The code in this repository is written for Animated Wall and is licensed under MIT (see LICENSE). The exception is the folder
`animated_wall/model`: it holds other people's work, with their license texts next to it. Animated Wall uses it to find the
sky, the water, people and other places on a picture and to understand short wishes, all without the internet.

| Component | License | License text | Where it comes from |
|---|---|---|---|
| EfficientViT-Seg B1, weights trained on ADE20K, converted to ONNX (`model.onnx`) | Apache License 2.0 | `efficientvit.txt` | https://huggingface.co/han-cai/efficientvit-seg, https://github.com/mit-han-lab/efficientvit |
| USER2-small, a model that turns a phrase into numbers, converted to ONNX and reduced to 8 bits (`words/model.onnx`) | Apache License 2.0 | `USER2-small.txt` | https://huggingface.co/deepvk/USER2-small, https://huggingface.co/onnx-community/USER2-small-ONNX |
| Anime-Face-Segmentation, UNet weights converted to ONNX, half precision (`parts.onnx`): hair, eyes, skin and clothes of a drawn character | MIT, Copyright (c) 2025 siyeong | `anime-face-segmentation.txt` | https://github.com/siyeong0/Anime-Face-Segmentation |
| anime-face-detector, HRNetV2 landmark weights converted to ONNX, half precision (`points.onnx`): 28 points of a drawn face | MIT, Copyright (c) 2021 hysts | `anime-face-detector.txt` | https://github.com/hysts/anime-face-detector, https://huggingface.co/hysts/anime-face-detector-hrnetv2 |
| MediaPipe Face Landmarker & Iris, converted to ONNX, half precision (`face.onnx`, `iris.onnx`): 478 facial landmarks, eyelid contours and iris rings | Apache License 2.0 | `mediapipe.txt` | https://github.com/google-ai-edge/mediapipe |
| RTMPose (Body7 & AP-10K), converted to ONNX (`pose.onnx` FP16, `animal.onnx` INT8): 17 human and 17 animal body keypoints (shoulders, elbows, wrists, hips, knees, ankles, paws, tail) | Apache License 2.0 | `rtmpose.txt` | https://github.com/open-mmlab/mmpose |
| Depth Anything V2 Small, converted to ONNX and reduced to 8 bits (`depth.onnx`): monocular depth map for 2.5D parallax, depth-aware lighting and particles | Apache License 2.0 | `depth-anything.txt` | https://github.com/DepthAnything/Depth-Anything-V2, https://huggingface.co/onnx-community/depth-anything-v2-small |
| ONNX Runtime Web 1.31.1 (`ort.*`, `ort-wasm-*`) | MIT, and the licenses of the libraries inside it | `onnxruntime.txt`, `onnxruntime-others.txt` | https://github.com/microsoft/onnxruntime |

EfficientViT-Seg was trained on the ADE20K data set. Its pictures are for non-commercial research only and are not part of
this repository or of the program. The authors of the two models for drawn faces do not say which pictures they were trained
on and provide them "as is". The table next to USER2-small (`words/table.bin`) is ours: `tools/words.py` makes it.

Pictures from the "Find a picture" sheet are not part of the program either. They come from Wikimedia Commons, the WordPress
Photo Directory, the Art Institute of Chicago, the Cleveland Museum of Art and The Met, and only when a person asks for them. Wallhaven and Pixabay
are off until the person turns them on. The author, the license and the link stay with every wallpaper made from them.

The built program for Windows also contains these components. The license texts of everything are in the `licenses` folder next
to the program. In this repository the texts for the first table are the `LICENSE-*` files in `animated_wall/model`.

| Component | License | License text | Where it comes from |
|---|---|---|---|
| Python and the libraries inside it (OpenSSL, libffi, bzip2 and others) | PSF License, and the licenses listed in its license file | `Python.txt` | https://www.python.org |
| pywebview | BSD-3-Clause | `pywebview.txt` | https://github.com/r0x0r/pywebview |
| Microsoft WebView2 SDK (two libraries and the loader, shipped with pywebview) | BSD-style, Microsoft Corporation | `WebView2.txt` | https://www.nuget.org/packages/Microsoft.Web.WebView2 |
| pythonnet, clr_loader | MIT | `pythonnet.txt`, `clr_loader.txt` | https://github.com/pythonnet |
| Pillow and the image libraries inside it | MIT-CMU and others, listed in its license file | `pillow.txt` | https://github.com/python-pillow/Pillow |
| bottle | MIT | `bottle.txt` | https://bottlepy.org |
| proxy_tools, taken from Werkzeug | BSD-2-Clause, Copyright (c) 2013 Armin Ronacher, 2014 Jonathan Tushman | `proxy_tools.txt` | https://github.com/jtushman/proxy_tools |
| truststore | MIT | `truststore.txt` | https://github.com/sethmlarson/truststore |
| cffi, pycparser | MIT-0, BSD-3-Clause | `cffi.txt`, `pycparser.txt` | https://github.com/python-cffi/cffi, https://github.com/eliben/pycparser |
| typing_extensions | PSF License | `typing_extensions.txt` | https://github.com/python/typing_extensions |
| PyInstaller bootloader | GPL with an exception that allows distributing built programs under any license | `pyinstaller.txt` | https://pyinstaller.org |

Animated Wall works together with Lively Wallpaper and Wallpaper Engine but does not contain any of their code or files.
ChatGPT, Gemini, Claude, Lively Wallpaper, Wallpaper Engine and Steam are trademarks of their owners. This project is not
affiliated with them.
