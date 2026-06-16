from __future__ import annotations

import base64
import html
import re
import sys
import time
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import gradio as gr
except ModuleNotFoundError as exc:  # pragma: no cover
    raise SystemExit("Gradio 未安装。请运行: python -m pip install -r requirements-reconstruction.txt") from exc

from apps.reconstruction_gui.gui_service import SERVICE
from services.reconstruction.models import JobRecord


MODE_ORDER = ["test", "standard", "high", "ultra"]
STAGE_LABELS = {
    "CREATED": "任务已创建",
    "VALIDATING": "校验与复制图片",
    "PROCESSING": "COLMAP 位姿求解",
    "TRAINING": "Splatfacto 训练",
    "EXPORTING": "导出 Gaussian Splat",
    "COMPLETED": "重建完成",
    "FAILED": "任务失败",
    "CANCELLED": "任务已取消",
    "IDLE": "等待启动",
}


CUSTOM_CSS = """
:root {
  --bg: #020713;
  --panel: rgba(7, 22, 39, 0.92);
  --line: rgba(72, 167, 255, 0.64);
  --line-hot: rgba(70, 232, 255, 0.95);
  --text: #eef8ff;
  --muted: #a8bed8;
  --blue: #2d8cff;
  --cyan: #2ce9ff;
  --green: #52f0a2;
  --red: #ff6680;
  --silver: #f4f8ff;
  --orange: #ff9a38;
  --gold: #ffd45a;
}

html, body, .gradio-container {
  min-height: 100%;
  color: var(--text) !important;
  font-family: Inter, "Segoe UI", "Microsoft YaHei", Arial, sans-serif !important;
  background:
    radial-gradient(circle at 78% 8%, rgba(41, 132, 255, 0.3), transparent 28%),
    radial-gradient(circle at 12% 14%, rgba(44, 233, 255, 0.13), transparent 30%),
    linear-gradient(90deg, rgba(66, 161, 255, 0.075) 1px, transparent 1px),
    linear-gradient(0deg, rgba(66, 161, 255, 0.055) 1px, transparent 1px),
    linear-gradient(180deg, #020713 0%, #061425 52%, #020713 100%) !important;
  background-size: auto, auto, 34px 34px, 34px 34px, auto !important;
}

.gradio-container::before {
  content: "";
  position: fixed;
  inset: 0;
  pointer-events: none;
  background:
    repeating-linear-gradient(0deg, rgba(255,255,255,0.025) 0 1px, transparent 1px 4px),
    radial-gradient(circle at center, transparent 0, rgba(0,0,0,0.34) 100%);
  z-index: 0;
}

footer, .api-docs, .built-with { display: none !important; }

#main-shell {
  position: relative;
  z-index: 1;
  max-width: 1540px;
  margin: 0 auto;
  padding: 12px 16px 22px;
}

.hero, .panel, .status-strip {
  position: relative;
  overflow: hidden;
  border: 2px solid var(--line);
  background:
    linear-gradient(135deg, rgba(11, 34, 61, 0.93), rgba(3, 10, 20, 0.97)),
    linear-gradient(90deg, rgba(255,255,255,0.035), transparent);
  box-shadow:
    0 24px 82px rgba(0,0,0,0.48),
    inset 0 0 44px rgba(45, 140, 255, 0.09);
}

.hero::before, .panel::before, .status-strip::before {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    linear-gradient(100deg, transparent, rgba(44,233,255,0.14), transparent),
    repeating-linear-gradient(90deg, rgba(90,170,255,0.045) 0 1px, transparent 1px 18px);
}

.hero {
  min-height: 335px;
  padding: 32px 36px;
  margin-bottom: 20px;
  border-radius: 10px;
  clip-path: polygon(0 20px, 20px 0, 100% 0, 100% calc(100% - 20px), calc(100% - 20px) 100%, 0 100%);
}

.hero-grid {
  position: relative;
  z-index: 2;
  display: grid;
  grid-template-columns: minmax(0, 1.02fr) minmax(420px, 0.98fr);
  gap: 34px;
  align-items: stretch;
}

.kicker {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  color: #8ed5ff;
  font-size: 15px;
  font-weight: 900;
  letter-spacing: 0.13em;
  text-transform: uppercase;
}

.kicker::before {
  content: "";
  width: 24px;
  height: 24px;
  border-radius: 8px;
  background: radial-gradient(circle, #9ff7ff 0 18%, transparent 19%), linear-gradient(135deg, #2ce9ff, #235cff);
  box-shadow: 0 0 20px rgba(44,233,255,0.85);
}

.hero h1 {
  margin: 24px 0 14px;
  color: var(--text);
  font-size: clamp(44px, 4.4vw, 70px);
  line-height: 1.04;
  letter-spacing: 0;
  text-shadow: 0 0 28px rgba(107,190,255,0.34);
}

.hero p {
  max-width: 850px;
  margin: 0 0 24px;
  color: #c2d4e8;
  font-size: 19px;
  line-height: 1.75;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.metric {
  border: 2px solid rgba(66,154,255,0.56);
  border-radius: 9px;
  padding: 14px 16px;
  background: rgba(5, 18, 33, 0.8);
}

.metric span {
  display: block;
  color: #77c8ff;
  font-size: 12px;
  font-weight: 900;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.metric strong {
  display: block;
  margin-top: 8px;
  color: white;
  font-size: 16px;
}

.robot-stage {
  position: relative;
  min-height: 285px;
  border: 2px solid rgba(44, 233, 255, 0.42);
  border-radius: 14px;
  background:
    radial-gradient(circle at 50% 62%, rgba(44,233,255,0.24), transparent 34%),
    linear-gradient(90deg, rgba(44,233,255,0.06) 1px, transparent 1px),
    linear-gradient(0deg, rgba(44,233,255,0.04) 1px, transparent 1px),
    rgba(1, 8, 18, 0.52);
  background-size: auto, 28px 28px, 28px 28px, auto;
  overflow: hidden;
}

.robot-stage::before {
  content: "";
  position: absolute;
  left: 11%;
  right: 11%;
  bottom: 22px;
  height: 42px;
  border: 2px solid rgba(44,233,255,0.32);
  border-radius: 50%;
  transform: perspective(420px) rotateX(68deg);
  box-shadow: 0 0 34px rgba(44,233,255,0.42);
  animation: robotOrbit 3.6s ease-in-out infinite;
}

.robot-stage::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, transparent 0 42%, rgba(44,233,255,0.14) 43%, transparent 45%);
  animation: scanline 4.2s linear infinite;
  pointer-events: none;
}

.robot-image {
  position: absolute;
  z-index: 2;
  width: min(92%, 560px);
  max-height: 94%;
  object-fit: contain;
  left: 50%;
  bottom: 18px;
  transform: translateX(-50%);
  filter: drop-shadow(0 0 24px rgba(44,233,255,0.38)) drop-shadow(0 28px 36px rgba(0,0,0,0.45));
  animation: robotFloat 3.8s ease-in-out infinite;
}

.robot-pulse {
  position: absolute;
  width: 74px;
  height: 74px;
  border: 2px solid rgba(82,240,162,0.55);
  border-radius: 50%;
  box-shadow: 0 0 24px rgba(82,240,162,0.35);
  animation: pulse 2.4s ease-out infinite;
}

.robot-pulse.left { left: 14%; bottom: 38px; }
.robot-pulse.right { right: 14%; bottom: 62px; animation-delay: 0.6s; }

.robot-caption {
  position: absolute;
  right: 22px;
  top: 20px;
  z-index: 3;
  color: #b8e7ff;
  font-size: 14px;
  font-weight: 900;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.robot-hud {
  position: absolute;
  left: 20px;
  bottom: 18px;
  z-index: 3;
  color: #76d9ff;
  font-size: 12px;
  font-weight: 900;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

@keyframes robotFloat {
  0%, 100% { transform: translateX(-50%) translateY(0) rotate(-0.5deg); }
  50% { transform: translateX(-50%) translateY(-10px) rotate(0.7deg); }
}

@keyframes robotOrbit {
  0%, 100% { opacity: 0.45; transform: perspective(420px) rotateX(68deg) scale(0.98); }
  50% { opacity: 0.92; transform: perspective(420px) rotateX(68deg) scale(1.05); }
}

@keyframes scanline {
  0% { transform: translateY(-120%); opacity: 0; }
  18%, 70% { opacity: 1; }
  100% { transform: translateY(120%); opacity: 0; }
}

@keyframes pulse {
  0% { opacity: 0.75; transform: scale(0.68); }
  100% { opacity: 0; transform: scale(1.5); }
}

.panel {
  border-radius: 10px;
  padding: 22px;
  min-height: 100%;
}

.panel-heading {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 16px;
}

.panel-title {
  color: white;
  font-size: 26px;
  line-height: 1.2;
  font-weight: 900;
}

.panel-code {
  color: #8ccfff;
  font-size: 13px;
  font-weight: 900;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.panel-note {
  position: relative;
  z-index: 2;
  margin: -4px 0 18px;
  color: var(--muted);
  font-size: 17px;
  line-height: 1.7;
}

.quality-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 10px 0 18px;
}

button.quality-card-button {
  min-height: 182px !important;
  align-items: flex-start !important;
  justify-content: flex-start !important;
  padding: 18px 16px !important;
  border: 2px solid rgba(63,154,255,0.58) !important;
  border-radius: 10px !important;
  color: #dceeff !important;
  background: rgba(3, 13, 26, 0.78) !important;
  box-shadow: inset 0 0 26px rgba(45,140,255,0.08);
  font-size: 16px !important;
  font-weight: 850 !important;
  line-height: 1.45 !important;
  text-align: left !important;
  white-space: pre-line !important;
  position: relative !important;
  overflow: hidden !important;
}

button.quality-card-button::after {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(110deg, transparent 0 38%, rgba(255,255,255,0.18) 48%, transparent 58% 100%);
  transform: translateX(-120%);
}

button.quality-test {
  border-color: rgba(244,248,255,0.68) !important;
  box-shadow: inset 0 0 24px rgba(244,248,255,0.08), 0 0 12px rgba(244,248,255,0.08);
}

button.quality-standard {
  border-color: rgba(45,140,255,0.72) !important;
  box-shadow: inset 0 0 24px rgba(45,140,255,0.12), 0 0 14px rgba(45,140,255,0.14);
}

button.quality-high {
  border-color: rgba(255,154,56,0.72) !important;
  box-shadow: inset 0 0 24px rgba(255,154,56,0.1), 0 0 14px rgba(255,154,56,0.14);
}

button.quality-ultra {
  border-color: rgba(255,212,90,0.76) !important;
  box-shadow: inset 0 0 26px rgba(255,212,90,0.12), 0 0 16px rgba(255,212,90,0.18);
}

button.quality-card-button.primary {
  border: 3px solid var(--line-hot) !important;
  color: white !important;
  background:
    linear-gradient(180deg, rgba(44,233,255,0.16), rgba(3,13,26,0.9)) !important;
  box-shadow:
    0 0 26px rgba(44,233,255,0.32),
    inset 0 0 34px rgba(44,233,255,0.12);
}

button.quality-test.primary {
  border-color: var(--silver) !important;
  animation: silverPulse 2.4s ease-in-out infinite !important;
}

button.quality-standard.primary {
  border-color: var(--blue) !important;
  animation: bluePulse 2.4s ease-in-out infinite !important;
}

button.quality-high.primary {
  border-color: var(--orange) !important;
  animation: orangePulse 2.1s ease-in-out infinite !important;
}

button.quality-ultra.primary {
  border-color: var(--gold) !important;
  color: #fff9d9 !important;
  background:
    radial-gradient(circle at 62% 26%, rgba(255,245,178,0.34), transparent 18%),
    repeating-radial-gradient(circle at 62% 26%, rgba(255,212,90,0.18) 0 2px, transparent 3px 18px),
    linear-gradient(180deg, rgba(255,212,90,0.18), rgba(3,13,26,0.92)) !important;
  animation: solarWave 4.8s ease-in-out infinite !important;
}

button.quality-ultra.primary::before {
  content: "";
  position: absolute;
  inset: -45%;
  pointer-events: none;
  background:
    conic-gradient(from 0deg, transparent 0 14deg, rgba(255,218,82,0.42) 18deg, transparent 25deg 48deg, rgba(255,246,180,0.28) 54deg, transparent 64deg),
    radial-gradient(circle, rgba(255,238,132,0.28), transparent 47%);
  opacity: 0.58;
  animation: goldRaySweep 8s linear infinite;
}

button.quality-ultra.primary::after {
  background:
    radial-gradient(circle at 50% 50%, rgba(255,245,170,0.56) 0 3%, rgba(255,212,90,0.24) 10%, transparent 31%),
    radial-gradient(circle at 50% 50%, transparent 0 42%, rgba(255,212,90,0.2) 45%, transparent 52%);
  animation: solarHalo 4.2s ease-in-out infinite;
}

button.quality-card-button.primary:not(.quality-ultra)::after {
  animation: qualitySweep 2.4s ease-in-out infinite;
}

@keyframes silverPulse {
  0%, 100% { box-shadow: 0 0 18px rgba(244,248,255,0.24), inset 0 0 26px rgba(244,248,255,0.12); }
  50% { box-shadow: 0 0 34px rgba(244,248,255,0.46), inset 0 0 38px rgba(244,248,255,0.2); }
}

@keyframes bluePulse {
  0%, 100% { box-shadow: 0 0 20px rgba(45,140,255,0.34), inset 0 0 28px rgba(45,140,255,0.12); }
  50% { box-shadow: 0 0 40px rgba(44,233,255,0.46), inset 0 0 42px rgba(44,233,255,0.18); }
}

@keyframes orangePulse {
  0%, 100% { box-shadow: 0 0 20px rgba(255,154,56,0.3), inset 0 0 28px rgba(255,154,56,0.12); }
  50% { box-shadow: 0 0 42px rgba(255,154,56,0.54), inset 0 0 44px rgba(255,154,56,0.2); }
}

@keyframes solarWave {
  0%, 100% {
    box-shadow:
      0 0 24px rgba(255,212,90,0.36),
      0 0 54px rgba(255,170,48,0.16),
      inset 0 0 34px rgba(255,212,90,0.16);
  }
  50% {
    box-shadow:
      0 0 42px rgba(255,226,112,0.58),
      0 0 88px rgba(255,170,48,0.3),
      inset 0 0 52px rgba(255,232,134,0.25);
  }
}

@keyframes solarHalo {
  0% { transform: scale(0.74); opacity: 0.18; }
  42% { opacity: 0.62; }
  100% { transform: scale(1.55); opacity: 0; }
}

@keyframes goldRaySweep {
  0% { transform: rotate(0deg) scale(0.96); }
  50% { transform: rotate(180deg) scale(1.05); }
  100% { transform: rotate(360deg) scale(0.96); }
}

@keyframes qualitySweep {
  0% { transform: translateX(-120%); opacity: 0; }
  45% { opacity: 1; }
  100% { transform: translateX(120%); opacity: 0; }
}

.gradio-container input,
.gradio-container textarea,
.gradio-container select,
.gradio-container .wrap {
  font-size: 18px !important;
}

.gradio-container label,
.gradio-container label span {
  color: #a9d7ff !important;
  font-size: 15px !important;
  font-weight: 900 !important;
  letter-spacing: 0.04em;
}

.neo-input textarea,
.neo-input input,
.neo-number input {
  min-height: 54px !important;
  color: white !important;
  background: rgba(0, 8, 16, 0.76) !important;
  border: 2px solid rgba(80,166,255,0.64) !important;
  border-radius: 8px !important;
  font-weight: 800 !important;
}

.telemetry-panel {
  padding: 18px !important;
}

.telemetry-panel .panel-heading {
  margin-bottom: 10px !important;
}

.telemetry-panel .progress-card {
  padding: 12px !important;
  margin-bottom: 10px !important;
}

.telemetry-panel .progress-top {
  margin-bottom: 7px !important;
  font-size: 17px !important;
}

.telemetry-panel .progress-track {
  height: 14px !important;
}

.telemetry-panel .progress-meta {
  margin-top: 9px !important;
}

.telemetry-panel .neo-input input,
.telemetry-panel .neo-input textarea,
.telemetry-panel .neo-number input {
  min-height: 42px !important;
  font-size: 16px !important;
}

.telemetry-panel .block {
  margin-bottom: 8px !important;
  min-height: 0 !important;
}

.telemetry-panel .wrap {
  min-height: 0 !important;
}

.telemetry-panel .form,
.telemetry-panel .gap {
  gap: 8px !important;
}

.log-console textarea {
  min-height: 540px !important;
  color: #65f7ae !important;
  background:
    linear-gradient(90deg, rgba(48, 255, 190, 0.035) 1px, transparent 1px),
    linear-gradient(0deg, rgba(48, 255, 190, 0.025) 1px, transparent 1px),
    #010811 !important;
  background-size: 24px 24px !important;
  border: 2px solid rgba(82,240,162,0.58) !important;
  font-family: "Cascadia Mono", Consolas, monospace !important;
  font-size: 15px !important;
  line-height: 1.55 !important;
}

.log-panel {
  min-height: 0 !important;
}

.log-panel .panel-heading {
  margin-bottom: 8px !important;
}

.log-panel .block,
.log-panel .wrap,
.log-panel .log-console {
  flex: none !important;
}

.log-panel .log-console label {
  margin-bottom: 6px !important;
}

.log-panel .log-console textarea {
  min-height: 560px !important;
}

.output-panel {
  min-height: 0 !important;
}

.output-panel .panel-note {
  margin-bottom: 12px !important;
}

.output-panel .download-label {
  margin: 10px 0 6px !important;
}

.output-panel .download-card {
  min-height: 86px !important;
  height: 92px !important;
}

.output-panel .download-card .wrap {
  min-height: 66px !important;
  height: 72px !important;
}

.output-panel .download-card button,
.output-panel .download-card .center {
  min-height: 58px !important;
  height: 62px !important;
}

.button-row button {
  min-height: 54px !important;
  border: 2px solid rgba(88,180,255,0.62) !important;
  border-radius: 8px !important;
  font-size: 17px !important;
  font-weight: 900 !important;
}

button.launch-button,
.launch-button button {
  color: white !important;
  background: linear-gradient(135deg, #0f7cff, #19dbff) !important;
  box-shadow: 0 0 28px rgba(44,233,255,0.36) !important;
}

button.cancel-button,
.cancel-button button {
  color: white !important;
  background: linear-gradient(135deg, #49131c, #c23b52) !important;
}

.progress-card {
  border: 2px solid rgba(44,233,255,0.56);
  border-radius: 10px;
  padding: 16px;
  background: rgba(2, 11, 22, 0.72);
}

.progress-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  color: #dff6ff;
  font-size: 18px;
  font-weight: 900;
}

.progress-track {
  height: 18px;
  border-radius: 999px;
  overflow: hidden;
  border: 2px solid rgba(89,186,255,0.66);
  background: rgba(0, 8, 16, 0.94);
}

.progress-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #2378ff, #2ce9ff, #52f0a2);
  box-shadow: 0 0 22px rgba(44,233,255,0.55);
  transition: width 0.35s ease;
}

.progress-meta {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 12px;
  color: var(--muted);
  font-size: 14px;
}

.progress-meta strong {
  color: white;
  display: block;
  margin-top: 3px;
  font-size: 16px;
}

.exception-panel {
  position: relative;
  overflow: hidden;
  margin-top: 10px;
  border: 2px solid rgba(255,102,128,0.78);
  border-radius: 10px;
  padding: 14px;
  background:
    linear-gradient(135deg, rgba(47, 5, 14, 0.86), rgba(5, 10, 18, 0.95)),
    linear-gradient(90deg, rgba(255,102,128,0.08), transparent);
  box-shadow:
    0 0 26px rgba(255,102,128,0.18),
    inset 0 0 32px rgba(255,102,128,0.08);
}

.exception-panel::before {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    linear-gradient(100deg, transparent, rgba(255,102,128,0.13), transparent),
    repeating-linear-gradient(90deg, rgba(255,102,128,0.04) 0 1px, transparent 1px 18px);
}

.exception-panel.ok {
  border-color: rgba(82,240,162,0.72);
  background:
    linear-gradient(135deg, rgba(4, 34, 26, 0.78), rgba(3, 12, 22, 0.95)),
    linear-gradient(90deg, rgba(82,240,162,0.08), transparent);
  box-shadow: 0 0 22px rgba(82,240,162,0.14), inset 0 0 28px rgba(82,240,162,0.07);
}

.exception-panel.empty {
  border-color: rgba(109, 149, 188, 0.62);
  background:
    linear-gradient(135deg, rgba(9, 20, 34, 0.8), rgba(3, 10, 18, 0.95));
  box-shadow: inset 0 0 24px rgba(109,149,188,0.08);
}

.exception-head,
.exception-grid,
.exception-detail,
.exception-hint,
.exception-stderr {
  position: relative;
  z-index: 1;
}

.exception-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.exception-title {
  color: #fff;
  font-size: 19px;
  font-weight: 950;
}

.exception-badge {
  border: 1px solid currentColor;
  border-radius: 999px;
  padding: 4px 10px;
  color: #ff9bac;
  background: rgba(255,102,128,0.1);
  font-size: 12px;
  font-weight: 950;
  letter-spacing: 0.08em;
}

.exception-panel.ok .exception-badge {
  color: #70ffc0;
  background: rgba(82,240,162,0.1);
}

.exception-panel.empty .exception-badge {
  color: #a7bed8;
  background: rgba(167,190,216,0.08);
}

.exception-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 9px;
}

.exception-kv {
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 8px;
  padding: 8px 10px;
  background: rgba(0,8,16,0.56);
  color: #b9d2e8;
  font-size: 12px;
  font-weight: 850;
}

.exception-kv strong {
  display: block;
  margin-top: 3px;
  color: #fff;
  font-size: 14px;
}

.exception-detail {
  color: #ffe6eb;
  font-size: 15px;
  font-weight: 850;
  line-height: 1.55;
}

.exception-panel.ok .exception-detail,
.exception-panel.empty .exception-detail {
  color: #d7f8ff;
}

.exception-hint {
  margin-top: 8px;
  color: #ffd5dd;
  font-size: 13px;
  line-height: 1.55;
}

.exception-panel.ok .exception-hint,
.exception-panel.empty .exception-hint {
  color: #a8bed8;
}

.exception-stderr {
  margin-top: 9px;
  max-height: 112px;
  overflow: auto;
  white-space: pre-wrap;
  border: 1px solid rgba(255,102,128,0.34);
  border-radius: 8px;
  padding: 8px;
  color: #ffb7c3;
  background: rgba(0, 5, 10, 0.7);
  font-family: "Cascadia Mono", Consolas, monospace;
  font-size: 12px;
  line-height: 1.45;
}

.download-card {
  border: 2px solid rgba(68,157,255,0.58) !important;
  border-radius: 10px !important;
  background: rgba(4, 17, 32, 0.78) !important;
  padding: 10px !important;
}

.download-label {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 12px 0 8px;
  color: white;
  font-size: 17px;
  font-weight: 900;
}

.download-icon {
  display: inline-grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 11px;
  color: #dff7ff;
  border: 2px solid rgba(132,220,255,0.38);
  background: linear-gradient(135deg, rgba(44,233,255,0.42), rgba(35,92,255,0.3));
  box-shadow: inset 0 0 18px rgba(255,255,255,0.12), 0 0 18px rgba(44,233,255,0.18);
}

.status-strip {
  border-radius: 10px;
  margin-top: 18px;
  padding: 14px 18px;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.status-cell {
  color: var(--muted);
  font-size: 13px;
  font-weight: 900;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.status-cell strong {
  display: block;
  margin-top: 5px;
  color: white;
  font-size: 16px;
  letter-spacing: 0;
  text-transform: none;
}

.footer-note {
  text-align: center;
  color: #6f89aa;
  font-size: 13px;
  padding: 14px 0 0;
}

@media (max-width: 1100px) {
  .hero-grid, .metrics, .quality-grid, .status-strip {
    grid-template-columns: 1fr;
  }
  .hero {
    padding: 24px;
  }
}
"""


ROBOT_JS = """
() => {
  setInterval(() => {
    const clock = document.getElementById("system-clock");
    if (clock) clock.textContent = new Date().toLocaleTimeString();
  }, 1000);
}
"""


def _robot_data_uri() -> str:
    path = Path(__file__).resolve().parent / "assets" / "wheel_leg_robot.png"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"


def _zip_path(uploaded_zip: object | None) -> str | None:
    if uploaded_zip is None:
        return None
    if isinstance(uploaded_zip, str):
        return uploaded_zip
    return getattr(uploaded_zip, "name", None)


def _mode_settings(mode: str):
    return SERVICE.pipeline.settings.mode_settings(mode)


def _mode_button_label(mode: str, selected: str) -> str:
    cfg = _mode_settings(mode)
    prefix = "◆ " if mode == selected else ""
    return f"{prefix}{cfg.label}\n{cfg.expected_time} · {cfg.max_num_iterations} iterations\n{cfg.description}"


def _mode_info(mode: str) -> str:
    cfg = _mode_settings(mode)
    return f"{cfg.label} | {cfg.expected_time} | {cfg.max_num_iterations} iterations | {cfg.description}"


def _mode_button_updates(selected: str) -> tuple[Any, ...]:
    updates: list[Any] = [selected, _mode_info(selected)]
    for mode in MODE_ORDER:
        updates.append(
            gr.update(
                value=_mode_button_label(mode, selected),
                variant="primary" if mode == selected else "secondary",
            )
        )
    return tuple(updates)


def select_mode(mode: str) -> tuple[Any, ...]:
    return _mode_button_updates(mode)


def _extract_max_iterations(record: JobRecord | None) -> int:
    if record and record.command and "--max-num-iterations" in record.command:
        try:
            return int(record.command[record.command.index("--max-num-iterations") + 1])
        except (ValueError, IndexError):
            pass
    mode = record.mode if record and record.mode else "standard"
    return _mode_settings(mode).max_num_iterations


def _estimate_progress(record: JobRecord | None, logs: str) -> int:
    if record is None:
        return 0
    if record.status == "COMPLETED":
        return 100
    if record.status in {"FAILED", "CANCELLED"}:
        return max(0, min(99, int(record.progress_percent or 0)))
    if record.stage == "VALIDATING":
        return 8
    if record.stage == "PROCESSING":
        return 24
    if record.stage == "EXPORTING":
        return 94
    if record.stage == "TRAINING":
        matches = re.findall(r"(\d+)\s+\((\d+(?:\.\d+)?)%\)", logs)
        if matches:
            train_percent = float(matches[-1][1])
            return max(35, min(90, int(35 + train_percent * 0.55)))
        step_matches = re.findall(r"Step\s+(\d+)", logs, flags=re.IGNORECASE)
        if step_matches:
            max_iterations = max(1, _extract_max_iterations(record))
            train_percent = min(100.0, int(step_matches[-1]) * 100.0 / max_iterations)
            return max(35, min(90, int(35 + train_percent * 0.55)))
        return max(35, int(record.progress_percent or 35))
    return max(0, min(99, int(record.progress_percent or 0)))


def _progress_html(record: JobRecord | None, logs: str) -> str:
    percent = _estimate_progress(record, logs)
    stage = record.stage if record else "IDLE"
    mode = record.mode if record and record.mode else "standard"
    cfg = _mode_settings(mode)
    status = record.status if record else "IDLE"
    stage_label = STAGE_LABELS.get(stage, stage)
    return f"""
    <div class="progress-card">
      <div class="progress-top">
        <span>{stage_label}</span>
        <span>{percent}%</span>
      </div>
      <div class="progress-track"><div class="progress-fill" style="width:{percent}%"></div></div>
      <div class="progress-meta">
        <div>当前状态<strong>{status}</strong></div>
        <div>质量档位<strong>{cfg.label}</strong></div>
        <div>训练预算<strong>{cfg.max_num_iterations} iterations</strong></div>
      </div>
    </div>
    """


ERROR_GUIDES = {
    "E001": ("输入源错误", "VALIDATING", "输入路径不存在。", "检查本地图片目录或 ZIP 文件路径是否正确。"),
    "E002": ("图片读取失败", "VALIDATING", "没有找到可用于重建的图片。", "确认目录中包含 jpg/png/jpeg 等图片，或 ZIP 内确实有图片文件。"),
    "E003": ("有效图片不足", "VALIDATING", "有效图片数量低于最低要求。", "补充更多清晰、有重叠视角的照片，至少满足当前配置的最低数量。"),
    "E004": ("ZIP 文件异常", "VALIDATING", "上传的 ZIP 无法正常解压或格式无效。", "重新压缩图片目录后再上传，避免加密 ZIP 或损坏文件。"),
    "E101": ("Nerfstudio 数据处理命令缺失", "PROCESSING", "找不到 ns-process-data。", "进入 3dgs-nerfstudio 环境后检查 Nerfstudio CLI 是否安装并在 PATH 中。"),
    "E102": ("COLMAP 数据处理失败", "PROCESSING", "COLMAP 或数据预处理阶段失败。", "常见原因是图片重叠不足、纹理太少、依赖异常或路径不可访问；查看 pipeline.log 中 COLMAP 输出。"),
    "E104": ("COLMAP 位姿不足", "PROCESSING", "COLMAP 解出的有效相机位姿数量太少。", "这通常说明图片重叠、清晰度或视角连续性不足；请先使用稳定模式或补拍更多连续视角图片。"),
    "E201": ("Nerfstudio 训练命令缺失", "TRAINING", "找不到 ns-train。", "确认 Nerfstudio 安装完成，并在当前 conda 环境中启动 GUI。"),
    "E202": ("Splatfacto 训练失败", "TRAINING", "训练过程中发生异常。", "查看 stderr 和 pipeline.log；重点检查 CUDA、gsplat、显存、PyTorch 与 Nerfstudio 版本。"),
    "E203": ("CUDA 显存不足", "TRAINING", "训练阶段触发 CUDA out of memory。", "关闭占用显存的软件，降低质量档位，或减少训练分辨率/迭代配置后重试。"),
    "E204": ("Windows 训练访问冲突", "TRAINING", "Splatfacto/CUDA/gsplat 训练进程在 Windows 下发生访问冲突。", "系统会自动尝试稳定训练配置；若重试仍失败，下一步需要调整 Nerfstudio/gsplat/PyTorch CUDA 版本或切换 WSL2。"),
    "E301": ("训练配置缺失", "TRAINING", "训练结束后没有找到 config.yml。", "说明训练没有正常产出配置文件；检查训练日志末尾的真实异常。"),
    "E302": ("Gaussian Splat 导出失败", "EXPORTING", "ns-export 执行失败。", "检查导出命令、config.yml 路径和 Nerfstudio 导出日志。"),
    "E303": ("PLY 结果缺失", "EXPORTING", "导出后没有生成非空 .ply 文件。", "确认 export 阶段成功完成，并检查 exports 目录和 pipeline.log。"),
    "E401": ("任务并发冲突", "IDLE", "已有重建任务正在运行。", "等待当前任务完成，或先取消当前任务后再启动新任务。"),
    "E499": ("任务已取消", "CANCELLED", "任务被用户取消。", "如需重新测试，请清理残留任务目录后重新启动。"),
    "E999": ("未知异常", "UNKNOWN", "程序捕获到未归类异常。", "查看 job.json、stderr 和 pipeline.log 末尾，按原始错误继续排查。"),
}


def _error_code_prefix(error_code: str | None, error_message: str = "") -> str:
    text = f"{error_code or ''} {error_message or ''}"
    match = re.search(r"\bE\d{3}\b", text)
    return match.group(0) if match else ""


def _stderr_tail(record: JobRecord | None, logs: str) -> str:
    candidates = []
    if record and record.stderr:
        candidates.append(record.stderr)
    if logs:
        candidates.append(logs)
    text = "\n".join(part for part in candidates if part)
    if not text:
        return ""
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(lines[-10:])


def _colmap_attempt_html(record: JobRecord | None) -> str:
    attempts = record.colmap_attempts if record else None
    if not attempts:
        return ""
    selected = next((attempt for attempt in attempts if attempt.get("selected")), None)
    if not selected:
        selected = max(attempts, key=lambda item: int(item.get("pose_count") or 0))
    pose_count = int(selected.get("pose_count") or 0)
    total = int((record.valid_image_count or record.input_image_count or 0) if record else 0)
    pose_ratio = float(selected.get("pose_ratio") or 0.0)
    missing = max(0, total - pose_count)
    name = str(selected.get("name") or "-")
    return f"""
      <div class="exception-grid">
        <div class="exception-kv">COLMAP BEST<strong>{html.escape(name)}</strong></div>
        <div class="exception-kv">POSES<strong>{pose_count}/{total} ({pose_ratio:.1%})</strong></div>
      </div>
      <div class="exception-hint">Missing images not used by reconstruction: {missing}</div>
    """


def _exception_panel_html(
    record: JobRecord | None,
    logs: str,
    transient_error_message: str = "",
    transient_error_code: str = "",
) -> str:
    if record is None and not transient_error_message and not transient_error_code:
        return """
        <div class="exception-panel empty">
          <div class="exception-head">
            <div class="exception-title">任务异常诊断</div>
            <div class="exception-badge">NO TASK</div>
          </div>
          <div class="exception-detail">暂无</div>
          <div class="exception-hint">当前还没有可诊断的重建任务。</div>
        </div>
        """

    raw_error_code = transient_error_code or (record.error_code if record else "") or ""
    raw_error_message = transient_error_message or (record.error_message if record else "") or ""
    status = record.status if record else "IDLE"
    stage = record.stage if record else "IDLE"
    code = _error_code_prefix(raw_error_code, raw_error_message)

    if status not in {"FAILED", "CANCELLED"} and not raw_error_message and not raw_error_code:
        stage_label = STAGE_LABELS.get(stage, stage)
        colmap_html = _colmap_attempt_html(record)
        return f"""
        <div class="exception-panel ok">
          <div class="exception-head">
            <div class="exception-title">任务异常诊断</div>
            <div class="exception-badge">HEALTHY</div>
          </div>
          <div class="exception-grid">
            <div class="exception-kv">当前状态<strong>{html.escape(status)}</strong></div>
            <div class="exception-kv">当前阶段<strong>{html.escape(stage_label)}</strong></div>
          </div>
          <div class="exception-detail">任务运行良好</div>
          <div class="exception-hint">当前没有检测到中断错误。若任务正在运行，请继续观察进度条和 pipeline.log。</div>
          {colmap_html}
        </div>
        """

    title, guide_stage, likely_cause, next_action = ERROR_GUIDES.get(
        code,
        ERROR_GUIDES["E999"],
    )
    stage_label = STAGE_LABELS.get(stage, stage or guide_stage)
    detail = raw_error_message or likely_cause
    stderr = _stderr_tail(record, logs)
    command = " ".join(record.command) if record and record.command else ""
    return_code = "" if not record or record.return_code is None else str(record.return_code)
    command_html = ""
    if command or return_code:
        command_html = f"""
          <div class="exception-grid">
            <div class="exception-kv">Return Code<strong>{html.escape(return_code or '-')}</strong></div>
            <div class="exception-kv">Command<strong>{html.escape(command[:130] or '-')}</strong></div>
          </div>
        """
    stderr_html = ""
    if stderr:
        stderr_html = f'<div class="exception-stderr">{html.escape(stderr)}</div>'
    colmap_html = _colmap_attempt_html(record)
    return f"""
    <div class="exception-panel fail">
      <div class="exception-head">
        <div class="exception-title">任务异常诊断</div>
        <div class="exception-badge">{html.escape(code or "E999")}</div>
      </div>
      <div class="exception-grid">
        <div class="exception-kv">错误类型<strong>{html.escape(title)}</strong></div>
        <div class="exception-kv">失败阶段<strong>{html.escape(stage_label)}</strong></div>
      </div>
      <div class="exception-detail">{html.escape(detail)}</div>
      <div class="exception-hint">可能原因：{html.escape(likely_cause)}<br>建议处理：{html.escape(next_action)}</div>
      {colmap_html}
      {command_html}
      {stderr_html}
    </div>
    """


def _format_status(record: JobRecord | None, error_message: str = "", error_code: str = "") -> tuple[Any, ...]:
    if record is None:
        logs = ""
        return (
            "",
            "IDLE",
            "IDLE",
            0,
            logs,
            "",
            error_message,
            _progress_html(None, logs),
            _exception_panel_html(None, logs, error_message, error_code),
            None,
            None,
            None,
        )
    logs = SERVICE.read_log(record)
    return (
        record.job_id,
        record.status,
        record.stage,
        record.valid_image_count,
        logs,
        record.export_file,
        record.error_message or error_message,
        _progress_html(record, logs),
        _exception_panel_html(record, logs, error_message, error_code),
        record.export_file if record.export_file else None,
        str(Path(record.job_dir) / "job.json") if record.job_dir else None,
        record.log_file if record.log_file else None,
    )


def start_reconstruction(name: str, uploaded_zip: object | None, input_dir: str, mode: str) -> Iterator[tuple[Any, ...]]:
    zip_path = _zip_path(uploaded_zip)
    directory = input_dir.strip() if input_dir else ""
    start_result = SERVICE.start(name=name, input_dir=directory or None, zip_path=zip_path, mode=mode)
    if not start_result["accepted"]:
        yield _format_status(SERVICE.latest_record(), start_result["error_message"], start_result["error_code"])
        return
    while SERVICE.is_running():
        yield _format_status(SERVICE.latest_record())
        time.sleep(1)
    yield _format_status(SERVICE.latest_record())


def refresh_status() -> tuple[Any, ...]:
    return _format_status(SERVICE.latest_record())


def cancel_job() -> str:
    return SERVICE.cancel()


ROBOT_URI = _robot_data_uri()


with gr.Blocks(title="3DGS Local Reconstruction Workstation", fill_width=True) as demo:
    with gr.Column(elem_id="main-shell"):
        gr.HTML(
            f"""
            <section class="hero">
              <div class="hero-grid">
                <div>
                  <div class="kicker">LOCAL RECONSTRUCTION CONTROL CENTER</div>
                  <h1>3D Gaussian Splatting<br>三维重建工作台</h1>
                  <p>
                    面向本地多视角图片的 3DGS 重建控制台。支持图片校验、COLMAP 位姿求解、
                    Nerfstudio Splatfacto 训练、Gaussian Splat PLY 导出和实时任务日志追踪。
                  </p>
                  <div class="metrics">
                    <div class="metric"><span>Pipeline</span><strong>Images -> COLMAP -> 3DGS -> PLY</strong></div>
                    <div class="metric"><span>Runtime</span><strong>Local CUDA Workstation</strong></div>
                    <div class="metric"><span>Quality Modes</span><strong>Test / Standard / High / Ultra</strong></div>
                    <div class="metric"><span>Recommended</span><strong>标准模式 · 10-20 分钟</strong></div>
                  </div>
                </div>
                <div class="robot-stage" aria-hidden="true">
                  <div class="robot-caption">WHEEL-LEG ROBOT PLATFORM</div>
                  <img class="robot-image" src="{ROBOT_URI}" alt="轮足机器人展示图" />
                  <div class="robot-pulse left"></div>
                  <div class="robot-pulse right"></div>
                  <div class="robot-hud">3DGS LOCAL SCAN READY</div>
                </div>
              </div>
            </section>
            """
        )

        with gr.Row(equal_height=False):
            with gr.Column(scale=5, elem_classes=["panel"]):
                gr.HTML(
                    """
                    <div class="panel-heading">
                      <div class="panel-title">任务输入</div>
                      <div class="panel-code">INPUT SOURCE</div>
                    </div>
                    <p class="panel-note">
                      可上传图片 ZIP 或输入本地图片目录。点击质量卡片即可切换档位，默认推荐标准模式。
                    </p>
                    """
                )
                name = gr.Textbox(label="任务名称 TASK NAME", value="rabbit_scene", elem_classes=["neo-input"])
                uploaded_zip = gr.File(label="上传图片 ZIP UPLOAD IMAGES ZIP", file_types=[".zip"], elem_classes=["download-card"])
                input_dir = gr.Textbox(
                    label="本地图片目录 IMAGE DIRECTORY PATH",
                    placeholder=r"C:\Users\13417\Desktop\photo_test_rabbit",
                    elem_classes=["neo-input"],
                )
                mode_state = gr.State("standard")
                mode_info = gr.Textbox(label="当前档位说明 MODE PROFILE", value=_mode_info("standard"), elem_classes=["neo-input"])
                with gr.Row(elem_classes=["quality-grid"]):
                    test_btn = gr.Button(_mode_button_label("test", "standard"), elem_classes=["quality-card-button", "quality-test"])
                    standard_btn = gr.Button(
                        _mode_button_label("standard", "standard"),
                        variant="primary",
                        elem_classes=["quality-card-button", "quality-standard"],
                    )
                    high_btn = gr.Button(_mode_button_label("high", "standard"), elem_classes=["quality-card-button", "quality-high"])
                    ultra_btn = gr.Button(_mode_button_label("ultra", "standard"), elem_classes=["quality-card-button", "quality-ultra"])
                with gr.Row(elem_classes=["button-row"]):
                    start = gr.Button("启动重建 START", variant="primary", elem_classes=["launch-button"])
                    refresh = gr.Button("刷新状态 REFRESH")
                    cancel = gr.Button("取消任务 CANCEL", elem_classes=["cancel-button"])
                cancel_message = gr.Textbox(label="取消结果 CANCEL RESULT", elem_classes=["neo-input"])

            with gr.Column(scale=7, elem_classes=["panel", "telemetry-panel"]):
                gr.HTML(
                    """
                    <div class="panel-heading">
                      <div class="panel-title">任务监控</div>
                      <div class="panel-code">TASK TELEMETRY</div>
                    </div>
                    """
                )
                progress = gr.HTML(_progress_html(None, ""))
                with gr.Row():
                    job_id = gr.Textbox(label="JOB_ID", placeholder="等待任务创建", elem_classes=["neo-input"])
                    valid_count = gr.Number(label="有效图片数量 VALID IMAGE COUNT", precision=0, elem_classes=["neo-number"])
                with gr.Row():
                    status = gr.Textbox(label="当前状态 CURRENT STATUS", elem_classes=["neo-input"])
                    stage = gr.Textbox(label="当前阶段 CURRENT STAGE", elem_classes=["neo-input"])
                export_path = gr.Textbox(label="最终结果路径 OUTPUT FILE", elem_classes=["neo-input"])
                error_message = gr.Textbox(label="错误信息 ERROR MESSAGE", elem_classes=["neo-input"])
                exception_panel = gr.HTML(_exception_panel_html(None, ""))

        with gr.Row(equal_height=False):
            with gr.Column(scale=8, elem_classes=["panel", "log-panel"]):
                gr.HTML(
                    """
                    <div class="panel-heading">
                      <div class="panel-title">实时日志控制台</div>
                      <div class="panel-code">pipeline.log</div>
                    </div>
                    """
                )
                logs = gr.Textbox(label="pipeline.log", lines=24, elem_classes=["log-console"])

            with gr.Column(scale=4, elem_classes=["panel", "output-panel"]):
                gr.HTML(
                    """
                    <div class="panel-heading">
                      <div class="panel-title">结果文件</div>
                      <div class="panel-code">OUTPUT FILES</div>
                    </div>
                    <p class="panel-note">任务完成后下载 PLY；失败时下载 job.json 和 pipeline.log 排查。</p>
                    <div class="download-label"><span class="download-icon">PLY</span><span>Gaussian Splat 文件</span></div>
                    """
                )
                ply_file = gr.File(label=".ply 下载", elem_classes=["download-card"])
                gr.HTML('<div class="download-label"><span class="download-icon">JSON</span><span>任务配置 job.json</span></div>')
                job_json = gr.File(label="job.json 下载", elem_classes=["download-card"])
                gr.HTML('<div class="download-label"><span class="download-icon">LOG</span><span>执行日志 pipeline.log</span></div>')
                log_file = gr.File(label="pipeline.log 下载", elem_classes=["download-card"])

        gr.HTML(
            """
            <section class="status-strip">
              <div class="status-cell">SYSTEM STATUS<strong>READY</strong></div>
              <div class="status-cell">GPU<strong>RTX 4070 Laptop GPU</strong></div>
              <div class="status-cell">ENGINE<strong>Nerfstudio Splatfacto</strong></div>
              <div class="status-cell">LOCAL TIME<strong id="system-clock">--:--:--</strong></div>
            </section>
            <div class="footer-note">3DGS Reconstruction MVP · Local first · Explicit logs · Deterministic output folders</div>
            """
        )

    mode_outputs = [mode_state, mode_info, test_btn, standard_btn, high_btn, ultra_btn]
    test_btn.click(lambda: select_mode("test"), outputs=mode_outputs)
    standard_btn.click(lambda: select_mode("standard"), outputs=mode_outputs)
    high_btn.click(lambda: select_mode("high"), outputs=mode_outputs)
    ultra_btn.click(lambda: select_mode("ultra"), outputs=mode_outputs)

    outputs = [
        job_id,
        status,
        stage,
        valid_count,
        logs,
        export_path,
        error_message,
        progress,
        exception_panel,
        ply_file,
        job_json,
        log_file,
    ]
    start.click(start_reconstruction, inputs=[name, uploaded_zip, input_dir, mode_state], outputs=outputs)
    refresh.click(refresh_status, outputs=outputs)
    cancel.click(cancel_job, outputs=[cancel_message])


if __name__ == "__main__":
    demo.launch(css=CUSTOM_CSS, js=ROBOT_JS)
