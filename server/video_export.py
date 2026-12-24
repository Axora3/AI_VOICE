"""Ready-to-open video projects for a narration bundle: HyperFrames (index.html at the bundle root) and Remotion (Narration.tsx).
Formats follow the public docs: hyperframes docs/concepts/{compositions,data-attributes}.mdx, remotion <Sequence>, <Audio>, staticFile."""
from __future__ import annotations

import html
import json

from mn_layer.chunker import CHAPTER


def chapters(scenes: list[dict], original: str) -> list[dict]:
    """Headings ("Бүлэг 1", "1-р бүлэг", "# Title") matched to the scene that starts with them."""
    heads = [m.group(0).strip().lstrip("#").strip() for m in CHAPTER.finditer(original)]
    out, k = [], 0
    norm = lambda s: "".join(ch for ch in s.lower() if ch.isalpha())
    for h in heads:
        key = norm(h)[:18]
        for i in range(k, len(scenes)):
            if key and key in norm(scenes[i]["text"]):
                out.append({"title": h, "scene": scenes[i]["id"], "start": scenes[i]["start"]})
                k = i + 1
                break
    return out


def hyperframes(title: str, duration: float, scenes: list[dict]) -> str:
    clips = "\n".join(f'  <section id="scene-{s["id"]}" class="clip scene" data-start="{s["start"]:.3f}" data-duration="{max(0.05, s["end"] - s["start"]):.3f}" data-track-index="1">'
                      f'{"<h2>" + html.escape(s["speaker"]) + "</h2>" if s.get("speaker") else ""}<p>{html.escape(s["text"])}</p></section>' for s in scenes)
    return f"""<!doctype html>
<html lang="mn">
<head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
  #root {{ position: relative; width: 1920px; height: 1080px; background: #0d0f12; color: #f5f5f7; font-family: "Segoe UI", sans-serif; overflow: hidden; }}
  .scene {{ position: absolute; inset: auto 160px 120px; text-align: center; }}
  .scene p {{ font-size: 54px; line-height: 1.35; margin: 0; }}  .scene h2 {{ font-size: 34px; color: #f2b880; margin: 0 0 12px; }}
</style></head>
<body>
<!-- Add each scene's picture as <img class="clip" data-start data-duration data-track-index="0"> with the same times. Render: npx hyperframes render -->
<div id="root" data-composition-id="root" data-start="0" data-duration="{duration:.3f}" data-width="1920" data-height="1080">
  <audio id="narration" src="master.wav" data-start="0" data-duration="{duration:.3f}" data-track-index="2"></audio>
{clips}
</div>
</body></html>
"""


def remotion(duration: float, scenes: list[dict], fps: int = 30) -> str:
    rows = json.dumps([{"from": s["startFrame30"], "frames": s["durationInFrames30"], "text": s["text"], "speaker": s.get("speaker") or ""} for s in scenes], ensure_ascii=False, indent=2)
    return f"""// Put master.wav in the Remotion project's public/ folder, then register:
// <Composition id="Narration" component={{Narration}} durationInFrames={{DURATION}} fps={{{fps}}} width={{1920}} height={{1080}} />
import React from "react";
import {{ AbsoluteFill, Audio, Sequence, staticFile }} from "remotion";

export const DURATION = {max(1, round(duration * fps))};
const SCENES = {rows};

export const Narration: React.FC = () => (
  <AbsoluteFill style={{{{ backgroundColor: "#0d0f12", color: "#f5f5f7" }}}}>
    <Audio src={{staticFile("master.wav")}} />
    {{SCENES.map((s, i) => (
      <Sequence key={{i}} from={{s.from}} durationInFrames={{s.frames}}>
        <AbsoluteFill style={{{{ justifyContent: "flex-end", alignItems: "center", padding: 120, textAlign: "center" }}}}>
          {{s.speaker ? <div style={{{{ fontSize: 34, color: "#f2b880" }}}}>{{s.speaker}}</div> : null}}
          <div style={{{{ fontSize: 54, lineHeight: 1.35 }}}}>{{s.text}}</div>
        </AbsoluteFill>
      </Sequence>
    ))}}
  </AbsoluteFill>
);
"""
