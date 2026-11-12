function isFlashEnabled() {
    var flash = false;
    try {
        var fo = new ActiveXObject('ShockwaveFlash.ShockwaveFlash');
        if(fo) flash = true;
    } catch (e) {
        if (navigator.mimeTypes && navigator.mimeTypes['application/x-shockwave-flash'] != undefined &&
        navigator.mimeTypes['application/x-shockwave-flash'].enabledPlugin) {
            flash = true;
        }
    }
    return flash;
}

function loadingScreenUpdate() {
    if (! isFlashEnabled()) {
        var gif = document.getElementById("loading_gif");  // only on the old pages
        if (gif) gif.style.display = "none";
        document.getElementById("loading_message").innerHTML= '<b>Flash açık değil.</b><br>Flash\'ı açıp sayfayı <a href="javascript: document.location.reload()">yenileyin</a>.';
        //document.getElementById("flash_enabler").style.display = "block";
    }
    else {
        document.getElementById("loading_message").innerHTML = 'Oyun yükleniyor...';
        document.getElementById("inner_progress_bar").style.width = "10%";
    }
}