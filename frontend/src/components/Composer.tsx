/**
 * 聊天输入区组件
 * 处理问题输入、发送和停止当前流式请求
 */
import { ArrowUp, Square, Sparkles } from "lucide-react";
import { FormEvent, KeyboardEvent } from "react";
import { cn } from "../lib/format";

type ComposerProps = {
    value: string;
    disabled: boolean;
    isStreaming: boolean;
    onChange: (value: string) => void;
    onSubmit: () => void;
    onStop: () => void;
};

export function Composer({
    value,
    disabled,
    isStreaming,
    onChange,
    onSubmit,
    onStop,
}: ComposerProps) {
    const submit = (event: FormEvent) => {
        event.preventDefault();
        if (!disabled) onSubmit();
    };

    const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            if (!disabled) onSubmit();
        }
    };

    return (
        <form onSubmit={submit} className="border-t border-line bg-surface px-5 py-5 lg:px-8">
            <div className="mx-auto max-w-4xl">
                <div className="flex items-end gap-3 rounded-2xl border border-line bg-canvas/70 p-2 transition focus-within:border-accent/30 focus-within:bg-surface focus-within:ring-4 focus-within:ring-accent/10">
                    <div className="hidden h-11 w-11 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent sm:grid">
                        <Sparkles className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <textarea
                        value={value}
                        onChange={(event) => onChange(event.target.value)}
                        onKeyDown={onKeyDown}
                        rows={1}
                        placeholder="问一个门店经营问题，例如：2025 年 3 月各门店营业额排名"
                        className="max-h-36 min-h-11 flex-1 resize-none bg-transparent px-2 py-3 text-[15px] leading-6 text-ink outline-none placeholder:text-faint"
                    />
                    <button
                        type={isStreaming ? "button" : "submit"}
                        onClick={isStreaming ? onStop : undefined}
                        disabled={!isStreaming && disabled}
                        className={cn(
                            "grid h-11 w-11 shrink-0 place-items-center rounded-xl text-white transition focus:outline-none focus:ring-4 focus:ring-accent/15",
                            isStreaming
                                ? "bg-danger hover:bg-danger/90"
                                : "bg-ink hover:bg-ink/90 disabled:cursor-not-allowed disabled:bg-ink/25",
                        )}
                        title={isStreaming ? "停止" : "发送"}
                        aria-label={isStreaming ? "停止" : "发送"}
                    >
                        {isStreaming ? (
                            <Square className="h-4 w-4 fill-current" aria-hidden="true" />
                        ) : (
                            <ArrowUp className="h-5 w-5" aria-hidden="true" />
                        )}
                    </button>
                </div>
                <p className="mt-3 text-center text-xs text-faint">
                    Enter 发送 · Shift + Enter 换行 · 结果由 SQL 实时查询生成
                </p>
            </div>
        </form>
    );
}
