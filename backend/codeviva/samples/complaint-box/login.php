<?php
require "config.php";
require "functions.php";

$message = "";
if ($_SERVER["REQUEST_METHOD"] === "POST") {
    $resident = findResident($pdo, $_POST["email"]);
    if ($resident && password_verify($_POST["password"], $resident["password"])) {
        session_regenerate_id(true);
        $_SESSION["resident"] = $resident;
        header("Location: index.php");
        exit;
    }
    $message = "Wrong email or password";
}
include "views/login.html.php";
