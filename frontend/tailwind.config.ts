/**
 * Tailwind CSS 主题配置
 *
 * 设计语言：现代极简。
 * - 浅灰画布 + 白色卡片
 * - 大留白、圆角卡片、轻阴影、弱边框
 */
import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          '"Inter"',
          '"PingFang SC"',
          '"Noto Sans SC"',
          '"Microsoft YaHei"',
          "system-ui",
          "sans-serif",
        ],
        mono: ['"JetBrains Mono"', '"SFMono-Regular"', "Consolas", "monospace"],
      },
      colors: {
        // 页面与容器
        canvas: "#f5f6f8",
        surface: "#ffffff",
        // 文字层级
        ink: "#141821",
        muted: "#6b7280",
        faint: "#9aa1ab",
        // 边框
        line: "#e7e9ee",
        // 主色与状态色
        accent: "#4f46e5",
        "accent-soft": "#eef0ff",
        success: "#0f9d76",
        warn: "#d98407",
        danger: "#e05252",
      },
      boxShadow: {
        soft: "0 1px 2px rgba(20, 24, 33, 0.05)",
        card: "0 1px 2px rgba(20, 24, 33, 0.04), 0 12px 32px -18px rgba(20, 24, 33, 0.18)",
        lift: "0 2px 6px rgba(20, 24, 33, 0.06), 0 18px 44px -22px rgba(20, 24, 33, 0.24)",
      },
    },
  },
  plugins: [],
} satisfies Config;
