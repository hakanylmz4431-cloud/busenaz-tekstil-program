@app.errorhandler(Exception)
def errors(e):
    logging.exception(e)
    if isinstance(e, NotFound):
        return render_template('error.html', msg='Sayfa bulunamadı.'), 404
    if isinstance(e, HTTPException):
        return render_template('error.html', msg=e.description), e.code
    return render_template(
        'error.html',
        msg='Beklenmeyen hata. İşlem kaydedilememiş olabilir.'
    ), 500
