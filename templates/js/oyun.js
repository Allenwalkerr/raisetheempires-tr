// The game page (templates/oyun_cerceve.html). Written for Chromium 82 too (the installer's Flash browser).
function tamEkran() {
	var kutu = document.getElementById("oyun-kutusu");
	if (document.fullscreenElement || document.webkitFullscreenElement) {
		(document.exitFullscreen || document.webkitExitFullscreen).call(document);
	} else if (kutu.requestFullscreen) {
		kutu.requestFullscreen();
	} else if (kutu.webkitRequestFullscreen) {
		kutu.webkitRequestFullscreen();
	}
}
