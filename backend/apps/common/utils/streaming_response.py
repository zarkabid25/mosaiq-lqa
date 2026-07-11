import json
from django.http import StreamingHttpResponse
from django.core.serializers.json import DjangoJSONEncoder
from typing import Iterator, Any
from apps.common.utils.response import ResponseBuilder


class StreamingResponseBuilder:
    """
    Streaming responses for large datasets
    """

    @staticmethod
    def stream_json_response(
        data_iterator: Iterator[Any],
        message: str = "Data streamed successfully",
        chunk_size: int = 1000,
    ) -> StreamingHttpResponse:
        """
        Stream JSON response for large datasets
        """

        def generate_response():
            # Start response structure
            response_start = {
                "status": "success",
                "message": message,
                "data": [],
                "meta": {"streaming": True, "chunk_size": chunk_size},
            }

            # Send opening structure
            yield "{"
            yield f'"status": "{response_start["status"]}",'
            yield f'"message": "{response_start["message"]}",'
            yield f'"meta": {json.dumps(response_start["meta"])},'
            yield '"data": ['

            # Stream data chunks
            first_item = True
            item_count = 0

            for item in data_iterator:
                if not first_item:
                    yield ","
                else:
                    first_item = False

                yield json.dumps(item, cls=DjangoJSONEncoder)
                item_count += 1

                # Optional: Add periodic metadata updates
                if item_count % chunk_size == 0:
                    yield f',{{"_chunk_info": {{"processed": {item_count}}}}}'

            # Close response structure
            yield "],"
            yield f'"total_items": {item_count}'
            yield "}"

        return StreamingHttpResponse(
            generate_response(), content_type="application/json"
        )

    @staticmethod
    def stream_csv_response(
        data_iterator: Iterator[Dict], filename: str = "data.csv"
    ) -> StreamingHttpResponse:
        """
        Stream CSV response for large datasets
        """
        import csv
        import io

        def generate_csv():
            # Buffer for CSV writing
            buffer = io.StringIO()

            # Get first item to determine headers
            first_item = next(data_iterator, None)
            if first_item:
                writer = csv.DictWriter(buffer, fieldnames=first_item.keys())
                writer.writeheader()
                buffer.seek(0)
                yield buffer.read()
                buffer.seek(0)
                buffer.truncate()

                # Write first item
                writer.writerow(first_item)
                buffer.seek(0)
                yield buffer.read()
                buffer.seek(0)
                buffer.truncate()

                # Write remaining items
                for item in data_iterator:
                    writer.writerow(item)
                    buffer.seek(0)
                    yield buffer.read()
                    buffer.seek(0)
                    buffer.truncate()

        response = StreamingHttpResponse(generate_csv(), content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
