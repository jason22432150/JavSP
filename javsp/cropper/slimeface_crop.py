from PIL import Image
from javsp.cropper.interface import Cropper, DefaultCropper
from javsp.cropper.utils import get_bound_box_by_face

class SlimefaceCropper(Cropper):
    def crop_specific(self, fanart: Image.Image, ratio: float) -> Image.Image:
        """
        使用 slimeface 進行人臉偵測裁切。

        - 若環境未安裝 `slimeface`（例如 macOS ARM 缺乏 wheel 只能編譯）則回退到預設裁切器。
        - 若 slimeface 偵測結果不完整（無人臉、格式不符等）也回退到預設裁切器。
        - 其他非預期錯誤則拋出，避免把真正的程式問題默默吞掉。
        """
        try:
            # 延後 import，避免缺少可選依賴時整個專案無法啟動
            from slimeface import detectRGB
        except ImportError:
            return DefaultCropper().crop_specific(fanart, ratio)

        try:
            bbox_confs = detectRGB(
                fanart.width,
                fanart.height,
                fanart.convert('RGB').tobytes(),
            )
        except Exception:
            return DefaultCropper().crop_specific(fanart, ratio)

        if not bbox_confs:
            return DefaultCropper().crop_specific(fanart, ratio)

        bbox_confs.sort(key=lambda conf_bbox: -conf_bbox[4])  # 最後一個值是 confidence
        best = bbox_confs[0]
        if len(best) < 5:
            return DefaultCropper().crop_specific(fanart, ratio)

        face = best[:-1]
        poster_box = get_bound_box_by_face(face, fanart.size, ratio)
        return fanart.crop(poster_box)

if __name__ == '__main__':
    from argparse import ArgumentParser

    arg_parser = ArgumentParser(prog='slimeface crop')

    arg_parser.add_argument('-i', '--image', help='path to image to detect')

    args, _ = arg_parser.parse_known_args()

    if(args.image is None):
        print("USAGE: slimeface_crop.py -i/--image [path]")
        exit(1)

    input = Image.open(args.image)
    im = SlimefaceCropper().crop(input)
    im.save('output.png')

