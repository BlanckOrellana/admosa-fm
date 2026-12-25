from django.http import HttpResponseRedirect


def redirect_see_other(to):
    response = HttpResponseRedirect(to)
    response.status_code = 303
    return response
