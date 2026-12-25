document.addEventListener("DOMContentLoaded", function () {
  var deleteModal = document.getElementById("deleteModal");
  if (!deleteModal) {
    return;
  }
  deleteModal.addEventListener("show.bs.modal", function (event) {
    var button = event.relatedTarget;
    if (!button) {
      return;
    }
    var form = deleteModal.querySelector("form");
    var filename = deleteModal.querySelector("[data-delete-filename]");
    if (form) {
      form.setAttribute("action", button.getAttribute("data-delete-url") || "");
    }
    if (filename) {
      filename.textContent = button.getAttribute("data-filename") || "";
    }
  });
});
