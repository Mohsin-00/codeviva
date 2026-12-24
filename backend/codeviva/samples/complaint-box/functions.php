<?php

const MAX_PHOTO_BYTES = 2000000;
const OPEN_LIMIT = 3;

function requireLogin()
{
    if (!isset($_SESSION["resident"])) {
        header("Location: login.php");
        exit;
    }
    return $_SESSION["resident"];
}

function requireOffice()
{
    $resident = requireLogin();
    if (!$resident["is_office"]) {
        http_response_code(403);
        exit("Only for the office");
    }
}

function findResident($pdo, $email)
{
    $statement = $pdo->prepare("SELECT * FROM residents WHERE email = ?");
    $statement->execute([$email]);
    return $statement->fetch();
}

function countOpen($pdo, $residentId)
{
    $statement = $pdo->prepare("SELECT COUNT(*) FROM complaints WHERE resident_id = ? AND status <> 'done'");
    $statement->execute([$residentId]);
    return $statement->fetchColumn();
}

function savePhoto($photo)
{
    if ($photo["error"] !== UPLOAD_ERR_OK || $photo["size"] > MAX_PHOTO_BYTES) {
        return null;
    }
    $name = "uploads/" . $photo["name"];
    move_uploaded_file($photo["tmp_name"], $name);
    return $name;
}

function urgency($category, $days)
{
    $points = $days;
    if ($category == "water" || $category == "electricity") {
        $points += 10;
    }
    if ($points >= 14) {
        return "urgent";
    }
    return $points > 7 ? "soon" : "normal";
}
