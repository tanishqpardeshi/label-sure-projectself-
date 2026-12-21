"""JSON/stdin adapter for the Node server; uses the shared offline vision boundary."""
import base64
import json
import sys

from .vision import prepare, recognize


def main():
    request = json.load(sys.stdin)
    if request["operation"] == "report":
        from .pdf import render

        images = request["images"]
        result = render(
            request["snapshot"],
            lambda image_id: base64.b64decode(images[image_id], validate=True),
        )
        print(json.dumps({"pdf": base64.b64encode(result).decode()}))
        return
    data = base64.b64decode(request["data"], validate=True)
    if request["operation"] == "prepare":
        display, metadata = prepare(
            data, request["filename"], request.get("rotation", 0), request.get("crop")
        )
        result = {"display": base64.b64encode(display).decode(), "metadata": metadata}
    else:
        result = recognize(data, request["image_id"], request["metadata"])
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError) as error:
        print(json.dumps({"error": str(error)}))
        sys.exit(2)
