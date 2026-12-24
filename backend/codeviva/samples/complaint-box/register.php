<?php
require "config.php";
require "functions.php";

$message = "";
if ($_SERVER["REQUEST_METHOD"] === "POST") {
    if (findResident($pdo, $_POST["email"])) {
        $message = "This email is already registered";
    } else {
        $statement = $pdo->prepare("INSERT INTO residents (name, room, email, password) VALUES (?, ?, ?, ?)");
        $hash = password_hash($_POST["password"], PASSWORD_DEFAULT);
        $statement->execute([$_POST["name"], $_POST["room"], $_POST["email"], $hash]);
        header("Location: login.php");
        exit;
    }
}
include "views/register.html.php";
