"""Koromaru Park — watch a seeded match or measure balance over many maps."""

import argparse
import json
from pathlib import Path

from pkg.analysis.evaluator import measure
from pkg.engine.modes import MODES
from pkg.replay import Replay, simulate


def positive(text):
    number = int(text)
    if number <= 0:
        raise argparse.ArgumentTypeError("1以上の整数を指定してください")
    return number


def arguments(argv=None):
    parser = argparse.ArgumentParser(description="ころまるパーク | まんまるマスコットの3D対戦")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--mode", choices=[*MODES, "all"], default="tag", help="対戦モード")
    source.add_argument("--from-replay", type=Path, help="保存済みJSONから同じ試合を再度映像化")
    parser.add_argument("--list-modes", action="store_true", help="全種目のルールを表示")
    parser.add_argument("--seed", type=int, help="地形とAI判断の再現用シード")
    parser.add_argument("--turns", type=positive, help="制限ターンを上書き")
    parser.add_argument("--balance", choices=["balanced", "runners", "hunters"])
    parser.add_argument(
        "--output", "-o", type=Path, help="出力先のMP4。all はディレクトリ、集計はJSON"
    )
    parser.add_argument(
        "--replay", action="store_true", help="各ターンの経路・判断・結果をJSONにも保存"
    )
    parser.add_argument(
        "--compilation", action="store_true", help="all の動画をチャプター付きの1本にもまとめる"
    )
    parser.add_argument(
        "--no-video", action="store_true", help="動画を作らずにシミュレーションのみ実行"
    )
    parser.add_argument(
        "--trials", type=positive, help="指定試合数を連続シードで集計。動画は作成しません"
    )
    parser.add_argument("--height", type=int, choices=[360, 540, 720, 1080], default=720)
    parser.add_argument("--fps", type=int, choices=[12, 24, 30, 60], default=24)
    parser.add_argument(
        "--camera", choices=["auto", "wide"], default="auto", help="自動切替または全景固定"
    )
    parser.add_argument("--silent", action="store_true", help="音楽・効果音をオフ")
    args = parser.parse_args(argv)
    if args.from_replay and args.no_video and args.output:
        parser.error("--from-replay の出力先には動画を指定してください")
    if args.from_replay and any(
        [args.replay, args.turns, args.seed is not None, args.trials, args.balance]
    ):
        parser.error("--from-replay は対戦設定や --replay と同時に指定できません")
    args.balance = args.balance or "balanced"
    if args.compilation and (args.mode != "all" or args.no_video or args.trials):
        parser.error("--compilation は --mode all の動画出力と一緒に指定してください")
    if args.trials and (args.replay or args.turns):
        parser.error("--trials は --replay または --turns と同時に指定できません")
    if args.trials and args.output and args.output.suffix.lower() != ".json":
        parser.error("--trials の出力先には .json を指定してください")
    if args.output and not args.trials:
        if args.mode == "all" and (
            args.output.suffix.lower() in {".mp4", ".json"} or args.output.is_file()
        ):
            parser.error("--mode all では --output にディレクトリを指定してください")
        if args.mode != "all" and args.no_video and args.output.suffix.lower() == ".json":
            args.replay = True
        elif args.mode != "all" and args.output.suffix.lower() != ".mp4":
            parser.error("動画の出力先には .mp4 を指定してください")
    return args


def main(argv=None):
    args = arguments(argv)
    if args.list_modes:
        for name, mode in MODES.items():
            print(f"{name:19} {mode.title}　{mode.objective}")
        return
    modes = list(MODES) if args.mode == "all" else [args.mode]
    if args.trials:
        reports = [
            measure(m, args.seed if args.seed is not None else 0, args.trials, args.balance)
            for m in modes
        ]
        summary = json.dumps(reports, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(exist_ok=True, parents=True)
            args.output.write_text(summary + "\n", encoding="utf-8")
        print(summary)
        return
    gallery, matches = [], []
    for mode in modes:
        seed = MODES[mode].showcase_seed if args.mode == "all" and args.seed is None else args.seed
        if args.from_replay:
            try:
                replay = Replay.load(args.from_replay)
            except (OSError, KeyError, ValueError, TypeError, OverflowError) as error:
                raise SystemExit(f"リプレイを読み込めませんでした  {error}") from error
        else:
            replay = simulate(mode, seed, args.turns, args.balance)
        if args.mode == "all":
            path = (args.output or Path("results")) / f"{mode}.mp4"
        else:
            path = args.output or Path("result.mp4")
        print(f"{MODES[replay.mode].title}  seed={replay.seed}  {replay.turns}ターン", flush=True)
        print(json.dumps(replay.report, ensure_ascii=False), flush=True)
        if args.replay:
            path.parent.mkdir(exist_ok=True, parents=True)
            record = path if path.suffix.lower() == ".json" else path.with_suffix(".json")
            replay.save(record)
            print(f"対戦記録  {record}", flush=True)
        if not args.no_video:
            from pkg.utils.visualizer import render_video

            length = render_video(
                replay,
                path,
                height=args.height,
                fps=args.fps,
                camera=args.camera,
                audio=not args.silent,
                progress=lambda idx, n, path=path: print(f"{path}   {idx}/{n}", flush=True),
            )
            print(f"保存完了  {path}", flush=True)
            if args.mode == "all":
                from pkg.render.gallery import entry

                gallery.append(entry(replay, path, args.fps, args.camera))
                matches.append((mode, path, length))
    if gallery:
        from pkg.render.gallery import save_gallery

        folder = args.output or Path("results")
        print(f"観戦ページ  {save_gallery(gallery, folder)}")
        if args.compilation:
            from pkg.render.collection import compile_matches

            collection = compile_matches(
                matches, folder / "koromaru.mp4", args.fps, not args.silent
            )
            print(f"全種目の動画  {collection}")


if __name__ == "__main__":
    main()
