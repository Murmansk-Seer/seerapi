"""WSGI transport for a configured portrait resolver."""

from http import HTTPStatus

from portrait_endpoint import handle, response


def create_application(resolver):
    def application(environ, start_response):
        # Gunicorn supplies RAW_URI. Fail closed if the host forwards only a
        # decoded PATH_INFO, which would hide encoded aliases.
        uri = environ.get('RAW_URI') or environ.get('REQUEST_URI')
        if not isinstance(uri, str):
            result = response(503)
        else:
            path, separator, query = uri.partition('?')
            result = handle(
                environ['REQUEST_METHOD'], path, query or separator, resolver
            )
        status = HTTPStatus(result.status)
        headers = list(result.headers.items())
        headers.append(('Content-Length', str(len(result.body))))
        start_response(f'{status.value} {status.phrase}', headers)
        return [result.body]

    return application
