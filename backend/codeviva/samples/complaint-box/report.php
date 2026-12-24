<?php
require "config.php";
require "functions.php";

$resident = requireLogin();
$message = "";

if ($_SERVER["REQUEST_METHOD"] === "POST") {
    if (countOpen($pdo, $resident["id"]) >= OPEN_LIMIT) {
        $message = "Please wait until one of your complaints is done";
    } else {
        $photo = isset($_FILES["photo"]) ? savePhoto($_FILES["photo"]) : null;
        $statement = $pdo->prepare(
            "INSERT INTO complaints (resident_id, category, text, photo, status) VALUES (:who, :category, :text, :photo, 'new')"
        );
        $statement->execute([
            "who" => $resident["id"],
            "category" => $_POST["category"],
            "text" => $_POST["text"],
            "photo" => $photo,
        ]);
        header("Location: index.php");
        exit;
    }
}
include "views/report.html.php";
